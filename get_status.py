#!/usr/bin/env python3
"""
Get Status Tool
Queries the current temperature readings and fan states
"""

import json
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from sensor_reader import SensorReader
from fan_controller import FanController


def main():
    """Query current sensor readings"""
    config_path = 'config.json'
    
    try:
        with open(config_path, 'r') as f:
            config = json.load(f)
    except FileNotFoundError:
        print(f"Error: {config_path} not found")
        return 1
    
    settings = config['settings']
    i2c_bus = settings.get('i2c_bus', 1)
    mux_address = int(settings.get('mux_address', '0x70'), 16)
    
    reader = SensorReader(i2c_bus, mux_address)
    
    if not reader.connect():
        print("Failed to connect to I2C bus")
        return 1
    
    print("="*70)
    print("OPTIMUS SERVICE - TEMPERATURE STATUS")
    print("="*70)
    
    for sensor_config in config['sensors']:
        name = sensor_config['name']
        display_name = sensor_config.get('display_name', name)
        
        reading = reader.read_sensor(sensor_config)
        
        if reading and reading.get('success'):
            temp = reading['temperature']
            print(f"\n{display_name}:")
            print(f"  Temperature: {temp:.1f}°C")
            
            if 'humidity' in reading:
                print(f"  Humidity: {reading['humidity']:.1f}%")
            
            if 'pressure' in reading:
                print(f"  Pressure: {reading['pressure']:.1f} hPa")
            
            # Show threshold status
            thresholds = sensor_config.get('thresholds', {})
            if temp >= thresholds.get('critical', 999):
                print(f"  Status: 🔴 CRITICAL (>{thresholds['critical']}°C)")
            elif temp >= thresholds.get('warning', 999):
                print(f"  Status: 🟡 WARNING (>{thresholds['warning']}°C)")
            else:
                print(f"  Status: 🟢 OK")
            
            # Show associated fans
            fans = sensor_config.get('fan_mapping', [])
            if fans:
                start_temp = sensor_config.get('fan_start_temp', 40)
                print(f"  Cooling: {', '.join(fans)} (starts at {start_temp}°C)")
        else:
            error = reading.get('error', 'Unknown error') if reading else 'No response'
            print(f"\n{display_name}: ❌ ERROR - {error}")
    
    reader.disconnect()
    
    print("\n" + "="*70)
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
