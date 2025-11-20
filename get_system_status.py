#!/usr/bin/env python3
"""
Get System Status Tool
Queries the supervisor for overall system health
"""

import json
import sys
from pathlib import Path

SUPERVISOR_STATUS = Path('/var/run/optimus/supervisor_status.json')
TEMP_STATUS = Path('/var/run/optimus/temp_status.json')


def main():
    """Display overall system status"""
    print("="*70)
    print("OPTIMUS SYSTEM STATUS")
    print("="*70)
    
    # Check supervisor
    if SUPERVISOR_STATUS.exists():
        with open(SUPERVISOR_STATUS, 'r') as f:
            supervisor = json.load(f)
        
        status = supervisor.get('system_status', 'UNKNOWN')
        timestamp = supervisor.get('timestamp', 'N/A')
        
        # Status indicator
        if status == 'OK':
            icon = '🟢'
        elif status == 'WARNING':
            icon = '🟡'
        elif status == 'CRITICAL':
            icon = '🔴'
        else:
            icon = '⚫'
        
        print(f"\nOverall Status: {icon} {status}")
        print(f"Last Update: {timestamp}")
        print("\nService Health:")
        
        services = supervisor.get('services', {})
        for service_name, health in services.items():
            status_val = health.get('status', 3)
            status_names = ['OK', 'WARNING', 'CRITICAL', 'ERROR']
            status_str = status_names[status_val] if status_val < len(status_names) else 'UNKNOWN'
            message = health.get('message', '')
            
            if status_val == 0:
                print(f"  ✓ {service_name}: {status_str}")
            else:
                print(f"  ✗ {service_name}: {status_str} - {message}")
    else:
        print("\n⚠️  Supervisor not running or status unavailable")
    
    # Show temperature details
    print("\n" + "-"*70)
    print("TEMPERATURE DETAILS")
    print("-"*70)
    
    if TEMP_STATUS.exists():
        with open(TEMP_STATUS, 'r') as f:
            temp_data = json.load(f)
        
        readings = temp_data.get('readings', {})
        for sensor_name, data in readings.items():
            display_name = data.get('display_name', sensor_name)
            
            if 'temperature' in data:
                temp = data['temperature']
                print(f"\n{display_name}: {temp:.1f}°C")
                
                if 'humidity' in data and data['humidity'] is not None:
                    print(f"  Humidity: {data['humidity']:.1f}%")
                
                if 'pressure' in data and data['pressure'] is not None:
                    print(f"  Pressure: {data['pressure']:.1f} hPa")
            else:
                error = data.get('error', 'No data')
                print(f"\n{display_name}: ERROR - {error}")
        
        # Show fan status
        fans = temp_data.get('fans', {})
        if any(speed > 0 for speed in fans.values()):
            print("\nActive Fans:")
            for fan_name, speed in fans.items():
                if speed > 0:
                    print(f"  {fan_name}: {speed*100:.0f}%")
    else:
        print("\n⚠️  Temperature monitor not running")
    
    print("\n" + "="*70)
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
