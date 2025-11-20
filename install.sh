#!/bin/bash
# Installation script for Optimus Temperature Monitor Service

set -e

echo "Installing Optimus Temperature Monitor Service..."

# Install Python dependencies (system packages)
echo "Installing Python dependencies..."
sudo apt-get install -y python3-smbus2 python3-requests

# Create log directory
echo "Creating log directory..."
sudo mkdir -p /var/log/optimus_service
sudo chown acp:acp /var/log/optimus_service

# Create runtime directory for status files
echo "Creating runtime directory..."
sudo mkdir -p /var/run/optimus
sudo chown acp:acp /var/run/optimus

# Install systemd services
echo "Installing systemd services..."
sudo cp optimus-temp-monitor.service /etc/systemd/system/
sudo cp optimus-supervisor.service /etc/systemd/system/
sudo systemctl daemon-reload

# Enable services
echo "Enabling services..."
sudo systemctl enable optimus-temp-monitor
sudo systemctl enable optimus-supervisor

echo ""
echo "✓ Installation complete!"
echo ""
echo "To start the services:"
echo "  sudo systemctl start optimus-temp-monitor"
echo "  sudo systemctl start optimus-supervisor"
echo ""
echo "To check status:"
echo "  sudo systemctl status optimus-temp-monitor"
echo "  sudo systemctl status optimus-supervisor"
echo ""
echo "To view logs:"
echo "  sudo journalctl -u optimus-temp-monitor -f"
echo "  sudo journalctl -u optimus-supervisor -f"
echo "  tail -f /var/log/optimus_service/temperature.log"
echo "  tail -f /var/log/optimus_service/supervisor.log"
echo ""
echo "To get current status:"
echo "  python3 get_status.py           # Temperature only"
echo "  python3 get_system_status.py    # Full system status"
