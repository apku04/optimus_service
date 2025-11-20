#!/usr/bin/env python3
"""
Optimus Supervisor Service
Monitors all Optimus services and controls HMI (OLED, LED, Buzzer)
"""

import json
import time
import logging
import signal
import sys
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict

try:
    import smbus2 as smbus
except ImportError:
    import smbus

try:
    from luma.core.interface.serial import i2c
    from luma.core.render import canvas
    from luma.oled.device import sh1106  # SH1106 is compatible with SH1107
    from PIL import ImageFont
    LUMA_AVAILABLE = True
except ImportError:
    LUMA_AVAILABLE = False
    logging.warning("luma.oled not available - OLED display disabled")

# Status file locations
STATUS_DIR = Path('/var/run/optimus')
SERVICE_FILES = {
    'temperature': STATUS_DIR / 'temp_status.json',
    # Add more services here as they're created
    # 'motor': STATUS_DIR / 'motor_status.json',
    # 'power': STATUS_DIR / 'power_status.json',
}

# OLED configuration - directly on I2C bus (no multiplexer)
OLED_ADDRESS = 0x3D  # Single OLED
I2C_BUS = 1


class SystemStatus:
    """Track overall system health"""
    OK = 0
    WARNING = 1
    CRITICAL = 2
    ERROR = 3
    
    NAMES = ['OK', 'WARNING', 'CRITICAL', 'ERROR']
    COLORS = ['green', 'yellow', 'red', 'red']


class OLEDDisplay:
    """OLED display interface using luma.oled - direct I2C connection"""
    def __init__(self, oled_address):
        """
        Initialize OLED display directly on I2C bus (no multiplexer)
        
        Args:
            oled_address: I2C address of OLED (e.g., 0x3C)
        """
        self.device = None
        
        if not LUMA_AVAILABLE:
            logging.warning("luma.oled not available - OLED display disabled")
            return
        
        try:
            serial = i2c(port=1, address=oled_address)
            # SH1107 is often 128x128, while default sh1106 is 128x64
            self.device = sh1106(serial, width=128, height=128, rotate=0)
            logging.info(f"Initialized OLED at 0x{oled_address:02X}")
            self.show_startup_screen()
        except Exception as e:
            logging.error(f"Failed to initialize OLED at 0x{oled_address:02X}: {e}")
            self.device = None

    def show_startup_screen(self):
        """Show a startup pattern to verify display works"""
        if not self.device:
            return
        
        try:
            with canvas(self.device) as draw:
                # Draw a box around the screen
                draw.rectangle(self.device.bounding_box, outline="white", fill="black")
                draw.text((10, 10), "Optimus", fill="white")
                draw.text((10, 30), "Supervisor", fill="white")
                draw.text((10, 50), "Starting...", fill="white")
            time.sleep(2)
        except Exception as e:
            logging.error(f"Failed to show startup screen: {e}")
    
    def display_text(self, lines, display_index=0):
        """
        Display text on OLED
        
        Args:
            lines (list): List of text lines to display
            display_index (int): Ignored (for compatibility, single OLED only)
        """
        if not self.device:
            return False
        
        try:
            with canvas(self.device) as draw:
                y = 0
                for line in lines:
                    if y > self.device.height - 10:
                        break
                    draw.text((0, y), line, fill="white")
                    y += 10
            logging.debug(f"OLED updated: {lines[0] if lines else '(empty)'}")
            return True
        except Exception as e:
            logging.error(f"Failed to display on OLED: {e}")
            return False


class OptimusSupervisor:
    def __init__(self, config_path='supervisor_config.json'):
        self.config = self.load_config(config_path)
        self.running = False
        self.service_health = defaultdict(lambda: {'status': SystemStatus.ERROR, 'last_seen': None})
        self.system_status = SystemStatus.OK
        self.buzzer_muted = False
        
        self.setup_logging()
        
        # Initialize OLED display (direct I2C connection)
        try:
            self.oled = OLEDDisplay(OLED_ADDRESS)
        except Exception as e:
            logging.error(f"Failed to initialize OLED: {e}")
            self.oled = None
    
    def load_config(self, config_path):
        """Load supervisor configuration"""
        try:
            with open(config_path, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            # Default config
            return {
                'check_interval': 2,
                'service_timeout': 10,
                'log_file': '/var/log/optimus_service/supervisor.log',
                'status_file': '/var/run/optimus/supervisor_status.json'
            }
    
    def setup_logging(self):
        """Configure logging"""
        log_file = self.config.get('log_file', '/var/log/optimus_service/supervisor.log')
        
        log_dir = Path(log_file).parent
        log_dir.mkdir(parents=True, exist_ok=True)
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler(sys.stdout)
            ]
        )
        
        self.logger = logging.getLogger(__name__)
        self.logger.info("Optimus Supervisor initialized")
    
    def start(self):
        """Start the supervisor service"""
        self.logger.info("Starting Optimus Supervisor")
        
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
        """Stop the supervisor service"""
        self.running = False
        self.logger.info("Optimus Supervisor stopped")
    
    def read_service_status(self, service_name, status_file):
        """Read status from a service's status file"""
        try:
            if not status_file.exists():
                self.logger.warning(f"Status file not found: {status_file}")
                return None
            
            # Check if file is stale
            file_age = time.time() - status_file.stat().st_mtime
            timeout = self.config.get('service_timeout', 10)
            
            if file_age > timeout:
                self.logger.warning(f"Status file stale: {file_age:.1f}s > {timeout}s")
                return {'error': 'Service timeout', 'age': file_age}
            
            with open(status_file, 'r') as f:
                return json.load(f)
                
        except Exception as e:
            self.logger.error(f"Failed to read {service_name} status: {e}")
            return None
    
    def check_service_health(self, service_name, status_file):
        """Check health of a single service"""
        status_data = self.read_service_status(service_name, status_file)
        
        if status_data is None:
            return SystemStatus.ERROR, "Service not responding"
        
        if 'error' in status_data:
            return SystemStatus.ERROR, status_data['error']
        
        # Check service-specific health
        if service_name == 'temperature':
            return self.check_temperature_health(status_data)
        
        # Default: if we got valid data, it's OK
        return SystemStatus.OK, "Service healthy"
    
    def check_temperature_health(self, status_data):
        """Analyze temperature service data"""
        readings = status_data.get('readings', {})
        
        max_status = SystemStatus.OK
        issues = []
        
        for sensor_name, data in readings.items():
            if 'error' in data:
                max_status = max(max_status, SystemStatus.ERROR)
                issues.append(f"{sensor_name}: {data['error']}")
                continue
            
            temp = data.get('temperature')
            if temp is None:
                continue
            
            # Check against thresholds (simplified)
            if temp > 70:
                max_status = max(max_status, SystemStatus.CRITICAL)
                issues.append(f"{sensor_name}: {temp:.1f}°C (CRITICAL)")
            elif temp > 60:
                max_status = max(max_status, SystemStatus.WARNING)
                issues.append(f"{sensor_name}: {temp:.1f}°C (Warning)")
        
        if issues:
            return max_status, "; ".join(issues)
        
        return SystemStatus.OK, "All temperatures normal"
    
    def update_system_status(self):
        """Aggregate status from all services"""
        max_status = SystemStatus.OK
        
        for service_name, status_file in SERVICE_FILES.items():
            health, message = self.check_service_health(service_name, status_file)
            
            self.service_health[service_name] = {
                'status': health,
                'message': message,
                'last_seen': datetime.now().isoformat()
            }
            
            max_status = max(max_status, health)
            
            if health != SystemStatus.OK:
                self.logger.warning(f"{service_name}: {SystemStatus.NAMES[health]} - {message}")
        
        self.system_status = max_status
    
    def update_oled(self):
        """Update OLED display with current status"""
        if not self.oled:
            return
        
        # Single OLED: Show system overview with temperature
        lines = [
            "=== OPTIMUS ===",
            f"Status: {SystemStatus.NAMES[self.system_status]}",
            f"Time: {datetime.now().strftime('%H:%M:%S')}",
            ""
        ]
        
        # Add service status
        for service_name, health in self.service_health.items():
            status_icon = "✓" if health['status'] == SystemStatus.OK else "✗"
            lines.append(f"{status_icon} {service_name}")
        
        # Add temperature info if available
        temp_status_file = SERVICE_FILES.get('temperature')
        if temp_status_file and temp_status_file.exists():
            temp_data = self.read_service_status('temperature', temp_status_file)
            if temp_data:
                lines.append("")
                readings = temp_data.get('readings', {})
                for sensor_name, data in list(readings.items())[:4]:  # Max 4 sensors to fit
                    if 'temperature' in data:
                        lines.append(f"{sensor_name[:9]}: {data['temperature']:.1f}C")
        
        self.oled.display_text(lines)
    
    def control_hmi(self):
        """Control LED and Buzzer based on system status"""
        # TODO: Implement GPIO control for LED and buzzer
        # This is a placeholder showing the logic
        
        if self.system_status == SystemStatus.CRITICAL and not self.buzzer_muted:
            # Buzzer pattern: fast beep
            self.logger.debug("Buzzer: CRITICAL alert")
        elif self.system_status == SystemStatus.ERROR and not self.buzzer_muted:
            # Buzzer pattern: slow beep
            self.logger.debug("Buzzer: ERROR alert")
        
        # LED colors would be set here based on self.system_status
        # GREEN for OK, YELLOW for WARNING, RED for CRITICAL/ERROR
    
    def write_status_file(self):
        """Write supervisor status to file"""
        try:
            status_file = Path(self.config.get('status_file', '/var/run/optimus/supervisor_status.json'))
            status_file.parent.mkdir(parents=True, exist_ok=True)
            
            status = {
                'supervisor': 'running',
                'system_status': SystemStatus.NAMES[self.system_status],
                'services': dict(self.service_health),
                'timestamp': datetime.now().isoformat()
            }
            
            with open(status_file, 'w') as f:
                json.dump(status, f, indent=2)
                
        except Exception as e:
            self.logger.warning(f"Failed to write status file: {e}")
    
    def monitor_loop(self):
        """Main monitoring loop"""
        check_interval = self.config.get('check_interval', 2)
        
        self.logger.info(f"Monitoring started. Check interval: {check_interval}s")
        
        while self.running:
            try:
                # Check all services
                self.update_system_status()
                
                # Update displays
                self.update_oled()
                
                # Control HMI
                self.control_hmi()
                
                # Write status
                self.write_status_file()
                
                # Wait for next check
                time.sleep(check_interval)
                
            except Exception as e:
                self.logger.error(f"Error in monitoring loop: {e}", exc_info=True)
                time.sleep(check_interval)


def main():
    """Main entry point"""
    config_path = sys.argv[1] if len(sys.argv) > 1 else 'supervisor_config.json'
    
    supervisor = OptimusSupervisor(config_path)
    supervisor.start()


if __name__ == "__main__":
    main()
