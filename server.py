from pyexpat import expat_CAPI
import tornado.ioloop
import tornado.web
import tornado.websocket
import subprocess
import threading
import queue
import os
import sys
import json
import time
import socket
from typing import Dict, Optional


def kill_process_on_port(port: int) -> bool:
    """
    Kill any process running on the specified port
    
    Args:
        port: The port number to check and clear
        
    Returns:
        bool: True if a process was killed, False if port was already free
    """
    try:
        # Find processes using the port
        result = subprocess.run(
            ['netstat', '-ano'], 
            capture_output=True, 
            text=True, 
            shell=True
        )
        
        if result.returncode != 0:
            print(f"Warning: Could not check port {port} status")
            return False
            
        lines = result.stdout.split('\n')
        pids_to_kill = []
        
        for line in lines:
            if f':{port}' in line and 'LISTENING' in line:
                parts = line.split()
                if len(parts) >= 5:
                    pid = parts[-1]
                    if pid.isdigit():
                        pids_to_kill.append(int(pid))
        
        if not pids_to_kill:
            print(f"Port {port} is free")
            return False
            
        print(f"Found {len(pids_to_kill)} process(es) using port {port}")
        
        # Kill the processes
        killed_count = 0
        for pid in pids_to_kill:
            try:
                print(f"Killing process PID {pid}...")
                subprocess.run(['taskkill', '/f', '/pid', str(pid)], 
                             capture_output=True, text=True)
                killed_count += 1
                print(f"Successfully killed PID {pid}")
            except Exception as e:
                print(f"Failed to kill PID {pid}: {e}")
        
        if killed_count > 0:
            print(f"Killed {killed_count} process(es) on port {port}")
            # Wait a moment for the port to be released
            time.sleep(1)
            return True
        else:
            print(f"Failed to kill any processes on port {port}")
            return False
            
    except Exception as e:
        print(f"Error checking/killing processes on port {port}: {e}")
        return False


def is_port_available(port: int) -> bool:
    """
    Check if a port is available for binding
    
    Args:
        port: The port number to check
        
    Returns:
        bool: True if port is available, False if in use
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(('localhost', port))
            return True
    except OSError:
        return False


class CMDWebSocket(tornado.websocket.WebSocketHandler):
    """Enhanced WebSocket handler for CMD communication with real-time output streaming"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cmd_process: Optional[subprocess.Popen] = None
        self.output_thread: Optional[threading.Thread] = None
        self.is_running = False
        self.message_buffer = ""
        self.last_send_time = time.time()
        self.output_queue = queue.Queue()
        self.output_processor_thread: Optional[threading.Thread] = None
    
    def open(self):
        """Called when a new WebSocket connection is opened"""
        print(f"New WebSocket connection opened: {self.request.remote_ip}")
        self.start_cmd_session()
    
    def on_message(self, message):
        """Handle incoming messages from the client"""
        try:
            command = message.strip()
            
            if command:
                if command.lower() in ['exit', 'quit']:
                    self.close_cmd_session()
                    self.write_message('Session closed.\n')
                    return
                
                # Send command to CMD process
                if self.cmd_process and self.cmd_process.stdin and not self.cmd_process.stdin.closed:
                    try:
                        print(f"Sending command: {command}")
                        # Encode the command to bytes for binary mode
                        command_bytes = (command + '\n').encode('cp437', errors='replace')
                        self.cmd_process.stdin.write(command_bytes)
                        self.cmd_process.stdin.flush()
                        print("Command sent successfully")
                        
                    except (BrokenPipeError, ValueError) as e:
                        print(f"Error sending command (broken pipe): {e}")
                        self.write_message(f'ERROR: CMD session ended unexpectedly\n')
                        self.close_cmd_session()
                    except Exception as e:
                        print(f"Error sending command: {e}")
                        self.write_message(f'ERROR: Error sending command: {str(e)}\n')
                else:
                    print("No CMD process or stdin available")
                    self.write_message('ERROR: No active CMD session\n')
            
        except Exception as e:
            self.write_message(f'ERROR: Error processing message: {str(e)}\n')
    
    def on_close(self):
        """Called when the WebSocket connection is closed"""
        print(f"WebSocket connection closed: {self.request.remote_ip}")
        self.close_cmd_session()
    
    def start_cmd_session(self):
        """Start a new CMD session with enhanced configuration for real-time output"""
        try:
            # Enhanced CMD process configuration for better real-time streaming
            self.cmd_process = subprocess.Popen(
                ['cmd.exe'],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=False,  # Use binary mode for read1() support
                bufsize=0,  # Unbuffered for real-time performance
                cwd=os.getcwd(),
                creationflags=(
                    subprocess.CREATE_NEW_PROCESS_GROUP | 
                    subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0
                )
            )
            
            self.is_running = True
            self.output_thread = threading.Thread(target=self._read_output_realtime, daemon=True)
            self.output_thread.start()
            
            # # Start output processor thread
            # self.output_processor_thread = threading.Thread(target=self._process_output_queue, daemon=True)
            # tornado.ioloop.IOLoop.current().run_in_executor(None, self.output_processor_thread.start)
            
            # Send welcome message
            self._send_output_immediate(
                'Windows Command Prompt session started.\n'
                'Type "exit" or "quit" to close the session.\n\n'
            )
            
        except Exception as e:
            error_msg = f'Failed to start CMD session: {str(e)}\n'
            print(f"Error starting CMD session: {e}")
            self._send_output_immediate(f'ERROR: {error_msg}')
    
    def _read_output_realtime(self):
        """Enhanced real-time output reading with proper race condition handling"""
        try:
            print("Starting real-time output reading thread...")
            
            while self.is_running and self.cmd_process:
                # Check if process is still running
                if self.cmd_process.poll() is not None:
                    print("CMD process ended")
                    break
                
                try:
                    # Read available data
                    raw_data = self.cmd_process.stdout.read(1024)  # Smaller chunks for better responsiveness
                    
                    if raw_data:
                        # Decode the binary data to text with robust error handling
                        try:
                            # Try Windows CMD default encoding first
                            decoded_data = raw_data.decode('cp437', errors='replace')
                        except UnicodeDecodeError:
                            try:
                                # Fallback to utf-8
                                decoded_data = raw_data.decode('utf-8', errors='replace')
                            except UnicodeDecodeError:
                                # Last resort: latin-1 (never fails)
                                decoded_data = raw_data.decode('latin-1', errors='replace')
                        
                        # Put data in queue for processing
                        try:
                            print("writing message")
                            tornado.ioloop.IOLoop.current().run_in_executor(None,self.write_message,decoded_data)
                            print("wrote message")
                        except Exception as e:
                            print(f"Error queuing output: {e}")
                            break
                    else:
                        # No data available, sleep briefly to avoid CPU spinning
                        print("waiting")
                        time.sleep(0.01)
                        
                except (ValueError, OSError) as e:
                    # Handle closed pipes/streams gracefully
                    print(f"Stream closed or invalid: {e}")
                    break
                except Exception as read_error:
                    print(f"Error reading from stdout: {read_error}")
                    time.sleep(0.1)  # Wait a bit longer on errors
                    
        except Exception as e:
            print(f"Error in _read_output_realtime: {e}")
            if self.is_running:
                # Only send error if WebSocket is still connected
                if self._is_websocket_connected():
                    tornado.ioloop.IOLoop.current().add_callback(
                        self._send_output_safe, f'ERROR: Error reading CMD output: {str(e)}\n'
                    )
        finally:
            print("Real-time output reading thread ended")
    
    def _process_output_queue(self):
        """Process output queue and send to WebSocket"""
        try:
            print("Starting output queue processor...")
            while self.is_running:
                try:
                    # Get data from queue with timeout
                    data = self.output_queue.get(timeout=0.1)
                    if data is not None:
                        print(f"Processing queued output: {repr(data[:50])}...")
                        self._send_output_safe(data)
                    self.output_queue.task_done()
                except queue.Empty:
                    # No data in queue, continue
                    time.sleep(0.1)
                    continue
                except Exception as e:
                    print(f"Error processing queue: {e}")
                    break
        except Exception as e:
            print(f"Error in output queue processor: {e}")
        finally:
            print("Output queue processor ended")
    
    def _is_websocket_connected(self):
        """Check if WebSocket connection is still active"""
        try:
            return (hasattr(self, 'ws_connection') and 
                   self.ws_connection and 
                   not self.ws_connection.stream.closed())
        except Exception:
            return False
    
    def _send_output_safe(self, data):
        """Safely send output to WebSocket with connection checking"""
        try:
            print(f"sending output : {data}") 
            
            if self._is_websocket_connected():
                # Use IOLoop callback to ensure we're on the main thread
                tornado.ioloop.IOLoop.current().run_in_executor(None,
                    self.write_message, data
                )
            else:
                print("WebSocket not connected, dropping output")
        except Exception as e:
            print(f"Error sending output: {e}")
    
    def _send_output_main_thread(self, data):
        """Send output from main thread (called via IOLoop callback)"""
        try:
            if self._is_websocket_connected():
                self.write_message(data)
                print(f"Successfully sent: {repr(data[:50])}...")
            else:
                print("WebSocket disconnected during send")
        except Exception as e:
            print(f"Error in main thread send: {e}")
    
    def _send_output_buffered(self, data):
        """Simplified buffering for better performance"""
        try:
            if not self._is_websocket_connected():
                return
                
            self.message_buffer += data
            current_time = time.time()
            
            # Send immediately if buffer contains newline or is getting large
            should_send = (
                '\n' in self.message_buffer or 
                len(self.message_buffer) > 512 or 
                current_time - self.last_send_time > 0.1
            )
            
            if should_send:
                self.write_message(self.message_buffer)
                self.message_buffer = ""
                self.last_send_time = current_time
                
        except Exception as e:
            print(f"Error in buffered output send: {e}")
    
    def _send_output_immediate(self, data):
        """Send output immediately without buffering (for system messages)"""
        try:
            if hasattr(self, 'ws_connection') and self.ws_connection and not self.ws_connection.stream.closed():
                self.write_message(data)
            else:
                print("WebSocket connection not available for immediate send")
        except Exception as e:
            print(f"Error sending immediate output: {e}")
    
    def close_cmd_session(self):
        """Enhanced CMD session cleanup with proper process termination"""
        print("Closing CMD session...")
        self.is_running = False
        
        # Flush any remaining buffered messages before closing
        if self.message_buffer:
            try:
                self._send_output_immediate(self.message_buffer)
                self.message_buffer = ""
            except Exception as e:
                print(f"Error flushing final buffer: {e}")
        
        if self.cmd_process:
            try:
                # Try graceful shutdown first
                if self.cmd_process.stdin and not self.cmd_process.stdin.closed:
                    try:
                        # Encode exit command for binary mode
                        exit_bytes = 'exit\n'.encode('cp437', errors='replace')
                        self.cmd_process.stdin.write(exit_bytes)
                        self.cmd_process.stdin.flush()
                        self.cmd_process.stdin.close()
                    except Exception as e:
                        print(f"Error sending exit command: {e}")
                
                # Wait for graceful termination with timeout
                try:
                    print("Waiting for graceful process termination...")
                    self.cmd_process.wait(timeout=3)
                    print("Process terminated gracefully")
                except subprocess.TimeoutExpired:
                    print("Process didn't terminate gracefully, forcing termination...")
                    # Force termination if needed
                    self.cmd_process.terminate()
                    try:
                        self.cmd_process.wait(timeout=2)
                        print("Process terminated forcefully")
                    except subprocess.TimeoutExpired:
                        print("Process didn't respond to terminate, killing...")
                        self.cmd_process.kill()
                        print("Process killed")
                        
            except Exception as e:
                print(f"Error during CMD cleanup: {e}")
            finally:
                self.cmd_process = None
        
        # Clean up output threads
        if self.output_thread and self.output_thread.is_alive():
            print("Waiting for output thread to finish...")
            self.output_thread.join(timeout=1)
            if self.output_thread.is_alive():
                print("Warning: Output thread didn't finish cleanly")
            else:
                print("Output thread finished cleanly")
        
        if self.output_processor_thread and self.output_processor_thread.is_alive():
            print("Waiting for output processor thread to finish...")
            self.output_processor_thread.join(timeout=1)
            if self.output_processor_thread.is_alive():
                print("Warning: Output processor thread didn't finish cleanly")
            else:
                print("Output processor thread finished cleanly")


class MainHandler(tornado.web.RequestHandler):
    """Main page handler"""
    
    def get(self):
        self.render("index.html")


class Application:
    """Enhanced Tornado application with better WebSocket configuration"""
    
    def __init__(self):
        self.app = tornado.web.Application([
            (r"/", MainHandler),
            (r"/ws", CMDWebSocket),
        ],
        template_path=os.path.dirname(__file__),
        static_path=os.path.join(os.path.dirname(__file__), "static"),
        debug=False,
        # Enhanced WebSocket settings for better performance
        websocket_ping_interval=30,  # Keep connections alive
        websocket_ping_timeout=10,
        )
    
    def run(self, port=8890, auto_kill_port=True):
        """Start the enhanced server with automatic port conflict resolution"""
        print("=" * 60)
        print("Enhanced Windows CMD Web Interface")
        print("=" * 60)
        print(f"Server starting on port {port}")
        
        # Check if port is available
        if not is_port_available(port):
            print(f"WARNING: Port {port} is currently in use")
            if auto_kill_port:
                print(f"Attempting to free port {port}...")
                if kill_process_on_port(port):
                    print(f"SUCCESS: Port {port} has been freed")
                    # Verify port is now free
                    if not is_port_available(port):
                        print(f"ERROR: Port {port} is still in use after cleanup")
                        print("   Please try a different port or manually kill the process")
                        return False
                else:
                    print(f"ERROR: Could not free port {port}")
                    print("   Please try a different port or manually kill the process")
                    return False
            else:
                print(f"ERROR: Port {port} is in use and auto-kill is disabled")
                print("   Use auto_kill_port=True or choose a different port")
                return False
        else:
            print(f"SUCCESS: Port {port} is available")
        
        print(f"Open your browser and go to: http://localhost:{port}")
        print(f"Enhanced streaming features:")
        print("   - Real-time stdout streaming")
        print("   - Optimized message buffering")
        print("   - Better Windows CMD encoding support")
        print("   - Robust error handling and cleanup")
        print("   - Automatic port conflict resolution")
        print("=" * 60)
        print("Press Ctrl+C to stop the server")
        print()
        
        try:
            self.app.listen(port)
            tornado.ioloop.IOLoop.current().start()
            return True
        except Exception as e:
            print(f"ERROR: Failed to start server on port {port}: {e}")
            return False


if __name__ == "__main__":
    if sys.platform != "win32":
        print("ERROR: This application is designed to run on Windows only.")
        print(f"   Current platform: {sys.platform}")
        sys.exit(1)
    
    # Optional: Check if running as administrator
    try:
        import ctypes
        is_admin = ctypes.windll.shell32.IsUserAnAdmin()
        if not is_admin:
            print("WARNING: Not running as administrator")
            print("   Some commands may not work properly")
            print()
    except Exception:
        pass  # Ignore if we can't check admin status
    
    app = Application()
    try:
        success = app.run(auto_kill_port=True)
        if not success:
            print("ERROR: Server failed to start")
            sys.exit(1)
    except KeyboardInterrupt:
        print("\n" + "=" * 60)
        print("Server shutdown requested")
        print("SUCCESS: Server stopped successfully")
        print("=" * 60)
    except Exception as e:
        print(f"ERROR: Failed to start server: {e}")
        sys.exit(1)
