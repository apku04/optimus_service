#!/usr/bin/env python3
"""
Fan Controller Module
Controls Klipper fans via Moonraker API based on temperature readings
"""

import logging
import requests

logger = logging.getLogger(__name__)


class FanController:
    def __init__(self, moonraker_url="http://localhost:7125"):
        self.moonraker_url = moonraker_url
        self.fan_states = {}  # Track current fan speeds
        
    def set_fan_speed(self, fan_name, speed):
        """
        Set fan speed via Klipper
        
        Args:
            fan_name (str): Klipper fan name (e.g., 'fan0')
            speed (float): Speed from 0.0 to 1.0
        """
        try:
            speed = max(0.0, min(1.0, speed))  # Clamp to 0-1
            
            gcode = f"SET_FAN_SPEED FAN={fan_name} SPEED={speed:.2f}"
            response = requests.post(
                f"{self.moonraker_url}/printer/gcode/script",
                params={"script": gcode},
                timeout=2
            )
            
            if response.status_code == 200:
                self.fan_states[fan_name] = speed
                logger.debug(f"Set {fan_name} to {speed*100:.0f}%")
                return True
            else:
                logger.error(f"Failed to set {fan_name}: HTTP {response.status_code}")
                return False
                
        except Exception as e:
            logger.error(f"Error setting {fan_name} speed: {e}")
            return False
    
    def calculate_fan_speed(self, temperature, start_temp, max_temp, min_speed, max_speed):
        """
        Calculate fan speed based on temperature curve
        
        Returns 0 if temp < start_temp
        Returns min_speed at start_temp
        Returns max_speed at max_temp
        Linear interpolation in between
        """
        if temperature < start_temp:
            return 0.0
        elif temperature >= max_temp:
            return max_speed
        else:
            # Linear interpolation
            temp_range = max_temp - start_temp
            speed_range = max_speed - min_speed
            temp_offset = temperature - start_temp
            
            return min_speed + (speed_range * temp_offset / temp_range)
    
    def update_fans_for_sensor(self, sensor_config, temperature, fan_configs):
        """
        Update all fans associated with a sensor based on its temperature
        
        Args:
            sensor_config (dict): Sensor configuration
            temperature (float): Current temperature reading
            fan_configs (list): List of fan configuration dicts
        """
        fan_mapping = sensor_config.get('fan_mapping', [])
        start_temp = sensor_config.get('fan_start_temp', 40)
        max_temp = sensor_config.get('fan_max_temp', 60)
        
        for fan_name in fan_mapping:
            # Find fan config
            fan_config = next((f for f in fan_configs if f['name'] == fan_name), None)
            if not fan_config:
                logger.warning(f"Fan config not found for {fan_name}")
                continue
            
            min_speed = fan_config.get('min_speed', 0.3)
            max_speed = fan_config.get('max_speed', 1.0)
            
            # Calculate required speed
            required_speed = self.calculate_fan_speed(
                temperature, start_temp, max_temp, min_speed, max_speed
            )
            
            # Only update if speed changed significantly (> 5%)
            current_speed = self.fan_states.get(fan_name, 0.0)
            if abs(required_speed - current_speed) > 0.05:
                klipper_name = fan_config.get('klipper_name', fan_name)
                self.set_fan_speed(klipper_name, required_speed)
    
    def get_fan_states(self):
        """Return current fan states"""
        return self.fan_states.copy()
    
    def shutdown_all_fans(self):
        """Turn off all fans"""
        logger.info("Shutting down all fans")
        for fan_name in list(self.fan_states.keys()):
            self.set_fan_speed(fan_name, 0.0)
