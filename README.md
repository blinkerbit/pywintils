# Windows CMD Web Interface

A web-based interface for Windows Command Prompt using Python Tornado. This application allows you to access and interact with Windows CMD through your web browser.

## Features

- **Web-based CMD Access**: Access Windows Command Prompt through any web browser
- **Real-time Communication**: WebSocket-based real-time command execution and output
- **Terminal-like Interface**: Modern, responsive web interface that mimics a terminal
- **Session Management**: Each browser connection gets its own CMD session
- **Cross-platform Web Access**: Access from any device with a web browser
- **Windows-only Backend**: Optimized for Windows CMD execution

## Requirements

- Windows operating system
- Python 3.7 or higher
- Modern web browser with WebSocket support

## Installation

1. Clone or download this repository
2. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

1. Start the server:
   ```bash
   python server.py
   ```

2. Open your web browser and navigate to:
   ```
   http://localhost:8888
   ```

3. Start typing commands in the web interface - they will be executed in a real Windows CMD session

## Features

- **Real-time Output**: See command output as it happens
- **Session Isolation**: Each browser tab gets its own CMD session
- **Command History**: Use arrow keys to navigate command history
- **Error Handling**: Proper error display and connection management
- **Responsive Design**: Works on desktop and mobile devices

## Security Note

⚠️ **Important**: This application provides direct access to your Windows Command Prompt through a web interface. Only run this on trusted networks and consider the security implications before deploying in production environments.

## Commands

The interface supports all standard Windows CMD commands:
- `dir` - List directory contents
- `cd <path>` - Change directory
- `type <file>` - Display file contents
- `copy <source> <dest>` - Copy files
- `move <source> <dest>` - Move files
- `del <file>` - Delete files
- `mkdir <name>` - Create directory
- `rmdir <name>` - Remove directory
- `ipconfig` - Network configuration
- `ping <host>` - Ping a host
- `tasklist` - List running processes
- `systeminfo` - System information
- `exit` or `quit` - Close CMD session

## Architecture

- **Backend**: Python Tornado web server with WebSocket support
- **Frontend**: HTML5 with JavaScript for real-time communication
- **Process Management**: Each WebSocket connection spawns a separate CMD process
- **Output Streaming**: Real-time output streaming from CMD to web interface

## Development

The application consists of:
- `server.py` - Main Tornado server with WebSocket handlers
- `index.html` - Web interface with terminal-like styling
- `requirements.txt` - Python dependencies

## License

This project is licensed under the MIT License - see the LICENSE file for details.
windows utilities over web using python
