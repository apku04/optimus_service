#!/usr/bin/env python3
"""
Temperature Monitor Service
Main service that monitors sensors and controls fans
"""

import json
import time
import logging
import signal
import sys
from pathlib import Path
from datetime import datetime

from sensor_reader import SensorReader
from fan_controller import FanController


# Status file for supervisor communication
STATUS_FILE = '/var/run/optimus/temp_status.json'


class TemperatureMonitor:
    def __init__(self, config_path='config.json'):
        self.config = self.load_config(config_path)
        self.running = False
        self.sensor_reader = None
        self.fan_controller = None
        self.current_readings = {}
        
        self.setup_logging()
        
    def load_config(self, config_path):
        """Load configuration from JSON file"""
        with open(config_path, 'r') as f:
            return json.load(f)
    
    def setup_logging(self):
        """Configure logging"""
        log_file = self.config['settings'].get('log_file', '/var/log/optimus_service/temperature.log')
        log_level = self.config['settings'].get('log_level', 'INFO')
        
        # Create log directory if it doesn't exist
        log_dir = Path(log_file).parent
        log_dir.mkdir(parents=True, exist_ok=True)
        
        # Configure logging
        logging.basicConfig(
            level=getattr(logging, log_level),
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler(sys.stdout)
            ]
        )
        
        self.logger = logging.getLogger(__name__)
        self.logger.info("Temperature Monitor initialized")
    
    def start(self):
        """Start the monitoring service"""
        self.logger.info("Starting Temperature Monitor Service")
        
        # Initialize components
        settings = self.config['settings']
        i2c_bus = settings.get('i2c_bus', 1)
        mux_address = int(settings.get('mux_address', '0x70'), 16)
        moonraker_url = settings.get('moonraker_url', 'http://localhost:7125')
        
        self.sensor_reader = SensorReader(i2c_bus, mux_address)
        self.fan_controller = FanController(moonraker_url)
        
        if not self.sensor_reader.connect():
            self.logger.error("Failed to connect to I2C bus. Exiting.")
            return
        
        # Setup signal handlers
        signal.signal(signal.SIGINT, self.signal_handler)
        signal.signal(signal.SIGTERM, self.signal_handler)
        
        self.running = True
        self.monitor_loop()
    
    def signal_handler(self, sig, frame):
        """Handle shutdown signals"""
        self.logger.info(f"Received signal {sig}. Shutting down...")
        self.stop()
    
    def stop(self):
        """Stop the monitoring service"""
        self.running = False
        
        if self.fan_controller:
            self.fan_controller.shutdown_all_fans()
        
        if self.sensor_reader:
            self.sensor_reader.disconnect()
        
        self.logger.info("Temperature Monitor Service stopped")
    
    def read_all_sensors(self):
        """Read all configured sensors"""
        readings = {}
        
        for sensor_config in self.config['sensors']:
            name = sensor_config['name']
            self.logger.debug(f"Reading sensor: {name}")
            
            reading = self.sensor_reader.read_sensor(sensor_config)
            
            if reading and reading.get('success'):
                readings[name] = {
                    'temperature': reading['temperature'],
                    'humidity': reading.get('humidity'),
                    'pressure': reading.get('pressure'),
                    'timestamp': datetime.now().isoformat(),
                    'display_name': sensor_config.get('display_name', name)
                }
                
                temp = reading['temperature']
                self.logger.info(f"{sensor_config['display_name']}: {temp:.1f}°C")
                
                # Check thresholds
                self.check_thresholds(sensor_config, temp)
                
                # Update fans
                self.fan_controller.update_fans_for_sensor(
                    sensor_config,
                    temp,
                    self.config['fans']
                )
            else:
                error = reading.get('error', 'Unknown error') if reading else 'No response'
                self.logger.error(f"Failed to read {name}: {error}")
                readings[name] = {
                    'error': error,
                    'timestamp': datetime.now().isoformat()
                }
        
        # Disable mux channels after reading
        self.sensor_reader.disable_mux_channels()
        
        return readings
    
    def check_thresholds(self, sensor_config, temperature):
        """Check if temperature exceeds thresholds and log warnings"""
        thresholds = sensor_config.get('thresholds', {})
        name = sensor_config['display_name']
        
        if temperature >= thresholds.get('shutdown', 999):
            self.logger.critical(f"CRITICAL: {name} reached SHUTDOWN threshold: {temperature:.1f}°C")
        elif temperature >= thresholds.get('critical', 999):
            self.logger.error(f"CRITICAL: {name} exceeded critical threshold: {temperature:.1f}°C")
        elif temperature >= thresholds.get('warning', 999):
            self.logger.warning(f"WARNING: {name} exceeded warning threshold: {temperature:.1f}°C")
    
    def monitor_loop(self):
        """Main monitoring loop"""
        poll_interval = self.config['settings'].get('poll_interval', 5)
        
        self.logger.info(f"Monitoring started. Poll interval: {poll_interval}s")
        
        while self.running:
            try:
                # Read all sensors
                self.current_readings = self.read_all_sensors()
                
                # Write status file for supervisor
                self.write_status_file()
                
                # Log fan states
                fan_states = self.fan_controller.get_fan_states()
                for fan_name, speed in fan_states.items():
                    if speed > 0:
                        self.logger.info(f"Fan {fan_name}: {speed*100:.0f}%")
                
                # Wait for next poll
                time.sleep(poll_interval)
                
            except Exception as e:
                self.logger.error(f"Error in monitoring loop: {e}", exc_info=True)
                time.sleep(poll_interval)
    
    def get_status(self):
        """Get current status (for external queries)"""
        return {
            'service': 'temperature_monitor',
            'status': 'running' if self.running else 'stopped',
            'readings': self.current_readings,
            'fans': self.fan_controller.get_fan_states() if self.fan_controller else {},
            'timestamp': datetime.now().isoformat()
        }
    
    def write_status_file(self):
        """Write status to file for supervisor"""
        try:
            status_dir = Path(STATUS_FILE).parent
            status_dir.mkdir(parents=True, exist_ok=True)
            
            with open(STATUS_FILE, 'w') as f:
                json.dump(self.get_status(), f, indent=2)
        except Exception as e:
            self.logger.warning(f"Failed to write status file: {e}")


def main():
    """Main entry point"""
    config_path = sys.argv[1] if len(sys.argv) > 1 else 'config.json'
    
    monitor = TemperatureMonitor(config_path)
    monitor.start()


if __name__ == "__main__":
    main()
