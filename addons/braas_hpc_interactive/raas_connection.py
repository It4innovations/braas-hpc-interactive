# ##### BEGIN GPL LICENSE BLOCK #####
#
#  This program is free software; you can redistribute it and/or
#  modify it under the terms of the GNU General Public License
#  as published by the Free Software Foundation; either version 3
#  of the License, or (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# ##### END GPL LICENSE BLOCK #####

# (c) IT4Innovations, VSB-TUO


import functools
import logging
import tempfile
import os
from pathlib import Path, PurePath
import typing
import asyncio

import os
import platform
import socket
import subprocess
import threading
import time
import shutil
from contextlib import closing

################################
import time
################################

import bpy
import braas_hpc 

#############################################################################
def get_job_local_storage_interactive(job_name):
    local_storage_interactive = Path(braas_hpc.raas_connection.get_pref_storage_dir()) / job_name / 'interactive'
    return local_storage_interactive    

def get_job_remote_storage_interactive(job_name):
    remote_storage_interactive = Path('interactive')
    return remote_storage_interactive

############################################################################
class SSHCommand(braas_hpc.raas_connection.SSHProcess):
    """
    SSH command execution using native OpenSSH.
    - Execute commands on remote host
    - Capture stdout/stderr
    - Support for long-running commands (infinite loops)
    """
    def __init__(
        self,
        user_host: str,                 # e.g. "user@remote-host"
        local_port: int,
        remote_host: str,
        remote_port: int,        
        command: str,                   # command to execute
        identity_file: str | None = None,
        ssh_path: str | None = None,    # path to ssh binary, default is found in PATH
        extra_ssh_opts: list[str] | None = None,
        auto_restart: bool = False      # Auto-restart for long-running commands
    ):
        super().__init__(
            user_host=user_host,
            identity_file=identity_file,
            auto_restart=auto_restart,
            check_interval_sec=5.0 if auto_restart else 0,
            ssh_path=ssh_path,
            extra_ssh_opts=extra_ssh_opts
        )
        self.command = command
        self.local_port = local_port
        self.remote_host = remote_host
        self.remote_port = remote_port

        self._stdout: str | None = None
        self._stderr: str | None = None
        self._returncode: int | None = None

    def _build_cmd(self) -> list[str]:
        cmd = [
            self.ssh_path,
            "-T",                     # no TTY
            # host key: accept a new host, refuse a changed key
            *braas_hpc.raas_connection.SYSTEM_SSH_HOST_KEY_OPTIONS,
            "-o", "ServerAliveInterval=30",
            "-o", "ServerAliveCountMax=3",
            "-o", "TCPKeepAlive=yes",
            "-L", f"{self.local_port}:{self.remote_host}:{self.remote_port}",
        ]

        if self.identity_file:
            cmd += ["-i", self.identity_file]

        # Add extra options (e.g., ProxyJump, Port, etc.)
        cmd += self.extra_ssh_opts

        cmd.append(self.user_host)
        # Wrap command in bash -c to properly handle shell metacharacters
        # cmd.append("bash")
        # cmd.append("-c")
        cmd.append(self.command)
        return cmd

    def start(self):
        """Start the SSH command process and keep it running (for long-running commands)."""
        print(f"[{self.__class__.__name__}] Starting SSH command: {self.command}")
        self._returncode = None
        super().start()

    def _watch_loop(self):
        """Read the output of the process; when it ends, keep its exit code and
        the rest of its output (see exit_info) and restart it only with
        auto_restart. Does not spin when the process has exited."""
        while not self._stop_evt.is_set():
            proc = self._proc
            if proc is None:
                break

            self._read_output()

            if proc.poll() is not None:
                try:
                    out, err = proc.communicate(timeout=1.0)
                    self._log_output("STDOUT", out)
                    self._log_output("STDERR", err)
                except Exception:
                    pass
                self._returncode = proc.returncode
                print(f"[{self.__class__.__name__}] SSH command exited with code {self._returncode}")

                if not self.auto_restart or self._stop_evt.wait(max(self.check_interval_sec, 2.0)):
                    break
                self._restart()
                continue

            self._stop_evt.wait(self.check_interval_sec or 0.05)

    def is_forwarding(self) -> bool:
        """True when the process runs and ssh listens on the local port."""
        return self.is_running() and SSHTunnel._is_port_listening('localhost', int(self.local_port))

    def exit_info(self) -> str | None:
        """Return why the command is not running (None while it runs)."""
        if self._proc is not None and self._proc.poll() is None:
            return None
        if self._proc is not None:
            return f"ssh exited with code {self._proc.returncode}"
        if self._returncode is not None:
            return f"ssh exited with code {self._returncode}"
        return "ssh is not running"

    def execute(self, timeout: float | None = None) -> tuple[str, str, int]:
        """
        Execute the SSH command synchronously and return (stdout, stderr, returncode).
        Use this for short-lived commands that complete.
        
        Args:
            timeout: Maximum time to wait for command completion
            
        Returns:
            Tuple of (stdout, stderr, returncode)
        """
        print(f"[{self.__class__.__name__}] Executing SSH command: {self.command}")
        self._start_process()
        
        try:
            stdout, stderr = self._proc.communicate(timeout=timeout)
            self._stdout = stdout
            self._stderr = stderr
            self._returncode = self._proc.returncode
            
            if stdout:
                self._log_output("STDOUT", stdout)
            if stderr:
                self._log_output("STDERR", stderr)
                
            print(f"[{self.__class__.__name__}] Command completed with return code: {self._returncode}")
        except subprocess.TimeoutExpired:
            print(f"[{self.__class__.__name__}] Command timed out after {timeout}s")
            self._kill_proc()
            raise TimeoutError(f"SSH command timed out after {timeout}s")
        finally:
            self._proc = None
        
        return self._stdout, self._stderr, self._returncode

    @property
    def stdout(self) -> str | None:
        """Get stdout from last execution."""
        return self._stdout

    @property
    def stderr(self) -> str | None:
        """Get stderr from last execution."""
        return self._stderr

    @property
    def returncode(self) -> int | None:
        """Get return code from last execution."""
        return self._returncode
    
    def is_running(self) -> bool:
        """Check if the SSH command process is currently running."""
        return self._is_healthy()


class SSHCommandJump(SSHCommand):
    """
    SSH command execution through a jump host using ProxyJump.
    - Execute commands on remote host via jump host
    - Support for long-running commands (infinite loops)
    - Automatic ProxyJump configuration
    """
    def __init__(
        self,
        user_host: str,                 # e.g. "user@remote-host" (final destination)
        jump_host: str,                 # e.g. "user@jump-host" (intermediate host)
        local_port: int,
        remote_port: int,
        command: str,                   # command to execute
        identity_file: str | None = None,
        ssh_path: str | None = None,
        extra_ssh_opts: list[str] | None = None,
        auto_restart: bool = False
    ):
        # Don't call super().__init__ yet, we need to set jump_host first
        self.jump_host = jump_host
        self.local_port = int(local_port)
        self.remote_port = int(remote_port)
        #self.remote_host = remote_host       
        
        # Now call parent constructor
        super().__init__(
            user_host=user_host,
            local_port=local_port,
            remote_host="localhost",
            remote_port=remote_port,          
            command=command,
            identity_file=identity_file,
            ssh_path=ssh_path,
            extra_ssh_opts=extra_ssh_opts,
            auto_restart=auto_restart
        )

    def _build_cmd(self) -> list[str]:
        """Build SSH command with ProxyJump."""
        cmd = [
            self.ssh_path,
            "-T",                     # no TTY
            "-J", self.jump_host,     # ProxyJump through jump host
            # host key: accept a new host, refuse a changed key
            *braas_hpc.raas_connection.SYSTEM_SSH_HOST_KEY_OPTIONS,
            "-o", "ServerAliveInterval=30",
            "-o", "ServerAliveCountMax=3",
            "-o", "TCPKeepAlive=yes",
            "-L", f"{self.local_port}:localhost:{self.remote_port}",
        ]

        if self.identity_file:
            cmd += ["-i", self.identity_file]

        # Add extra options
        cmd += self.extra_ssh_opts

        cmd.append(self.user_host)
        # Wrap command in bash -c to properly handle shell metacharacters
        # cmd.append("bash")
        # cmd.append("-c")
        cmd.append(self.command)
        return cmd

############################################################################
class SSHTunnel(braas_hpc.raas_connection.SSHProcess):
    """
    SSH tunnel management using native OpenSSH.
    - start/stop
    - health check, optional auto-restart
    - configurable SSH options
    """
    def __init__(
        self,
        user_host: str,                 # e.g. "user@remote-host"
        local_host: str = "localhost",
        local_port: int = 8000,
        remote_host: str = "localhost",
        remote_port: int = 8000,
        identity_file: str | None = None,
        auto_restart: bool = True,
        check_interval_sec: float = 5.0,
        ssh_path: str | None = None,    # path to ssh binary, default is found in PATH
        extra_ssh_opts: list[str] | None = None
    ):
        super().__init__(
            user_host=user_host,
            identity_file=identity_file,
            auto_restart=auto_restart,
            check_interval_sec=check_interval_sec,
            ssh_path=ssh_path,
            extra_ssh_opts=extra_ssh_opts
        )
        self.local_host = local_host
        self.local_port = int(local_port)
        self.remote_host = remote_host
        self.remote_port = int(remote_port)

    @staticmethod
    def _is_port_listening(host: str, port: int, timeout: float = 0.2) -> bool:
        with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as s:
            s.settimeout(timeout)
            try:
                return s.connect_ex((host, port)) == 0
            except OSError:
                return False

    def _build_cmd(self) -> list[str]:
        cmd = [
            self.ssh_path,
            "-N",                     # no remote command (just the tunnel)
            "-T",                     # no TTY
            # host key: accept a new host, refuse a changed key
            *braas_hpc.raas_connection.SYSTEM_SSH_HOST_KEY_OPTIONS,
            #"-o", "ExitOnForwardFailure=yes",
            "-o", "ServerAliveInterval=20",
            "-o", "ServerAliveCountMax=3",
            #"-o", "Compression=no",
            #"-c",  "aes128-gcm@openssh.com",  # fast cipher (on ARM without AES-NI consider chacha20-poly1305)
            #"-L", f"{self.local_host}:{self.local_port}:{self.remote_host}:{self.remote_port}",
            "-L", f"{self.local_port}:{self.remote_host}:{self.remote_port}",
        ]
        # ControlMaster can speed up repeated connections; not always available (Windows OpenSSH sometimes lacks it).
        # Safe to leave disabled; if desired, uncomment:
        # cmd += ["-M", "-S", f"/tmp/ssh-ctrl-{self.local_port}", "-o", "ControlPersist=10m"]

        if self.identity_file:
            cmd += ["-i", self.identity_file]

        # Add extra options (e.g., ProxyJump, Port, etc.)
        cmd += self.extra_ssh_opts

        cmd.append(self.user_host)
        return cmd

    def _is_healthy(self) -> bool:
        """Check if tunnel process is alive and port is listening."""
        proc_alive = super()._is_healthy()
        port_listening = self._is_port_listening(self.local_host, self.local_port)
        return proc_alive and port_listening

    def start(self, wait_ready_timeout: float = 10.0):
        print(f"[{self.__class__.__name__}] Starting SSH tunnel: {self.user_host} (local:{self.local_port} -> remote:{self.remote_host}:{self.remote_port})")
        
        if self._proc and self._proc.poll() is None:
            print(f"[{self.__class__.__name__}] Tunnel already running")
            return  # already running

        # if the port is already taken, raise a meaningful error
        if self._is_port_listening(self.local_host, self.local_port):
            error_msg = f"Local port {self.local_host}:{self.local_port} is already in use – choose a different one or close the existing tunnel first."
            print(f"[{self.__class__.__name__}] ERROR: {error_msg}")
            raise RuntimeError(error_msg)

        self._start_process()

        # Wait until the tunnel is actually listening
        deadline = time.time() + wait_ready_timeout
        while time.time() < deadline:
            if self._is_port_listening(self.local_host, self.local_port):
                print(f"[{self.__class__.__name__}] Tunnel is ready and listening on {self.local_host}:{self.local_port}")
                break
            # if ssh already failed, grab its error output
            if self._proc.poll() is not None:
                out, err = self._proc.communicate(timeout=0.2)
                error_msg = f"SSH tunnel failed to start:\nSTDOUT: {out}\nSTDERR: {err}"
                print(f"[{self.__class__.__name__}] ERROR: {error_msg}")
                if braas_hpc.raas_connection.is_verbose_debug():
                    print(error_msg)
                raise RuntimeError(error_msg)
            time.sleep(0.1)
        else:
            # Capture any output before stopping
            if self._proc and self._proc.poll() is None:
                try:
                    out, err = self._proc.communicate(timeout=0.5)
                    print(f"[{self.__class__.__name__}] Tunnel timeout - STDOUT: {out}")
                    print(f"[{self.__class__.__name__}] Tunnel timeout - STDERR: {err}")
                    if braas_hpc.raas_connection.is_verbose_debug():
                        print(f"SSH tunnel timeout - STDOUT: {out}\nSTDERR: {err}")
                except:
                    pass
            self.stop()
            error_msg = f"SSH tunnel did not become ready within {wait_ready_timeout}s. Check your connection or SSH keys."
            print(f"[{self.__class__.__name__}] ERROR: {error_msg}")
            raise TimeoutError(error_msg)

        # watcher (optional auto-restart)
        self._stop_evt.clear()
        if self.auto_restart:
            self._watcher = threading.Thread(target=self._watch_loop, daemon=True)
            self._watcher.start()

    def is_running(self) -> bool:
        """Check if the SSH command process is currently running."""
        return self._is_healthy()



class SSHTunnelAsyncSSHJump:
    """
    SSH tunnel through a jump host using AsyncSSH.
    Creates an SSH tunnel with port forwarding via a proxy jump (bastion host).
    - Uses AsyncSSH for SSH connections
    - Supports authentication via key file or password
    - Runs tunnel in background thread with asyncio event loop
    - Automatic reconnection support
    
    Example usage:
        # Using key file authentication
        tunnel = SSHTunnelAsyncSSHJump(
            user_host="user@destination-host.com",
            jump_host="user@bastion-host.com",
            local_port=8080,
            remote_port=80,
            identity_file="/path/to/private/key",
            key_password="key_passphrase",  # Optional
            auto_restart=True
        )
        tunnel.start()
        
        # Using password authentication
        tunnel = SSHTunnelAsyncSSHJump(
            user_host="user@destination-host.com",
            jump_host="user@bastion-host.com",
            local_port=8080,
            remote_port=80,
            password="your_password",
            auto_restart=False
        )
        tunnel.start()
        
        # Check if running
        if tunnel.is_running():
            print("Tunnel is active")
        
        # Stop the tunnel
        tunnel.stop()
    """
    def __init__(
        self,
        user_host: str,                 # e.g. "user@remote-host" (final destination)
        jump_host: str,                 # e.g. "user@jump-host" (intermediate host)
        local_port: int,
        remote_port: int,
        identity_file: str | None = None,
        key_password: str | None = None,
        password: str | None = None,
        auto_restart: bool = False
    ):
        self.user_host = user_host
        self.jump_host = jump_host
        self.local_port = int(local_port)
        self.remote_port = int(remote_port)
        self.identity_file = identity_file
        self.key_password = key_password
        self.password = password
        self.auto_restart = auto_restart
        
        # Parse user and host from strings
        self._parse_hosts()
        
        # Threading and connection state
        self._thread = None
        self._stop_event = threading.Event()
        self._running = False
        self._loop = None
        self._jump_conn = None
        self._dest_conn = None
        
        # Output capture for debugging
        self._stdout_buffer = []
        self._stderr_buffer = []
        self._max_buffer_lines = 100  # Keep last 100 lines
        
    def _parse_hosts(self):
        """Parse username and hostname from user@host strings."""
        # Parse jump host
        if self.jump_host:
            if '@' in self.jump_host:
                self.jump_user, self.jump_hostname = self.jump_host.split('@', 1)
            else:
                self.jump_user = os.getenv('USER', 'root')
                self.jump_hostname = self.jump_host
        else:
            self.jump_user = None
            self.jump_hostname = None
            
        # Parse destination host
        if '@' in self.user_host:
            self.dest_user, self.dest_hostname = self.user_host.split('@', 1)
        else:
            self.dest_user = os.getenv('USER', 'root')
            self.dest_hostname = self.user_host
    
    def _log_output(self, stream_name: str, output: str):
        """Log output with timestamp and process info."""
        if not output:
            return
            
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        prefix = f"[{timestamp}] [{self.__class__.__name__}] [{stream_name}]"
        
        for line in output.splitlines():
            if line.strip():
                log_msg = f"{prefix}: {line}"
                print(log_msg)
                
                # Store in buffer
                if stream_name == "STDOUT":
                    self._stdout_buffer.append(line)
                    if len(self._stdout_buffer) > self._max_buffer_lines:
                        self._stdout_buffer.pop(0)
                else:
                    self._stderr_buffer.append(line)
                    if len(self._stderr_buffer) > self._max_buffer_lines:
                        self._stderr_buffer.pop(0)
    
    def get_stdout(self) -> list[str]:
        """Get captured stdout lines."""
        return self._stdout_buffer.copy()
    
    def get_stderr(self) -> list[str]:
        """Get captured stderr lines."""
        return self._stderr_buffer.copy()
    
    def print_status(self):
        """Print current status and recent output."""
        print(f"\n=== {self.__class__.__name__} Status ===")
        print(f"Running: {self.is_running()}")
        print(f"\nRecent STDOUT ({len(self._stdout_buffer)} lines):")
        for line in self._stdout_buffer[-10:]:
            print(f"  {line}")
        print(f"\nRecent STDERR ({len(self._stderr_buffer)} lines):")
        for line in self._stderr_buffer[-10:]:
            print(f"  {line}")
        print("=" * 50)
    
    async def _forward_connection(self, reader, writer):
        """Handle a single connection forward from local to remote."""
        import asyncssh
        
        try:
            # Open connection through destination to remote port
            dest_reader, dest_writer = await self._dest_conn.open_connection('localhost', self.remote_port)
            
            # Bidirectional forwarding
            async def forward_data(src_reader, dst_writer):
                try:
                    while not self._stop_event.is_set():
                        data = await src_reader.read(8192)
                        if not data:
                            break
                        dst_writer.write(data)
                        await dst_writer.drain()
                except:
                    pass
                finally:
                    try:
                        dst_writer.close()
                        await dst_writer.wait_closed()
                    except:
                        pass
            
            # Run both directions concurrently
            await asyncio.gather(
                forward_data(reader, dest_writer),
                forward_data(dest_reader, writer),
                return_exceptions=True
            )
        except Exception as e:
            self._log_output("STDERR", f"Port forwarding error: {e}")
            if braas_hpc.raas_connection.is_verbose_debug():
                print(f"Port forwarding error: {e}")
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except:
                pass
    
    async def _run_tunnel_async(self):
        """Main tunnel loop running in asyncio event loop."""
        import asyncssh
        
        try:
            # Load client keys if needed
            client_keys = []
            if not self.password and self.identity_file:
                try:
                    if self.key_password:
                        client_keys = [asyncssh.read_private_key(self.identity_file, passphrase=self.key_password)]
                    else:
                        client_keys = [asyncssh.read_private_key(self.identity_file)]
                except Exception as e:
                    raise Exception(f"Failed to load SSH key: {e}")
            
            # Handle direct connection (no jump host) vs jump host connection
            if self.jump_hostname:
                # Connect to jump host
                self._log_output("STDOUT", f"Connecting to jump host: {self.jump_hostname}")
                if braas_hpc.raas_connection.is_verbose_debug():
                    print(f"Connecting to jump host: {self.jump_hostname}")
                
                if self.password:
                    self._jump_conn = await asyncssh.connect(
                        self.jump_hostname,
                        username=self.jump_user,
                        password=self.password,
                        **braas_hpc.raas_connection.asyncssh_host_key_options()
                    )
                else:
                    self._jump_conn = await asyncssh.connect(
                        self.jump_hostname,
                        username=self.jump_user,
                        client_keys=client_keys,
                        **braas_hpc.raas_connection.asyncssh_host_key_options()
                    )
                
                self._log_output("STDOUT", f"Connected to jump host: {self.jump_hostname}")
                
                # Connect to destination through jump host
                self._log_output("STDOUT", f"Creating tunnel to destination: {self.dest_hostname}")
                if braas_hpc.raas_connection.is_verbose_debug():
                    print(f"Creating tunnel to destination: {self.dest_hostname}")
                
                if self.password:
                    self._dest_conn = await self._jump_conn.connect_ssh(
                        self.dest_hostname,
                        username=self.dest_user,
                        password=self.password,
                        **braas_hpc.raas_connection.asyncssh_host_key_options()
                    )
                else:
                    self._dest_conn = await self._jump_conn.connect_ssh(
                        self.dest_hostname,
                        username=self.dest_user,
                        client_keys=client_keys,
                        **braas_hpc.raas_connection.asyncssh_host_key_options()
                    )
                self._log_output("STDOUT", f"Connected to destination: {self.dest_hostname}")
            else:
                # Direct connection without jump host
                self._log_output("STDOUT", f"Connecting directly to: {self.dest_hostname}")
                if braas_hpc.raas_connection.is_verbose_debug():
                    print(f"Connecting directly to: {self.dest_hostname}")
                
                if self.password:
                    self._dest_conn = await asyncssh.connect(
                        self.dest_hostname,
                        username=self.dest_user,
                        password=self.password,
                        **braas_hpc.raas_connection.asyncssh_host_key_options()
                    )
                else:
                    self._dest_conn = await asyncssh.connect(
                        self.dest_hostname,
                        username=self.dest_user,
                        client_keys=client_keys,
                        **braas_hpc.raas_connection.asyncssh_host_key_options()
                    )
                self._log_output("STDOUT", f"Connected directly to: {self.dest_hostname}")
            
            # Set up local port forwarding
            self._log_output("STDOUT", f"Setting up port forward: localhost:{self.local_port} -> localhost:{self.remote_port}")
            if braas_hpc.raas_connection.is_verbose_debug():
                print(f"Setting up port forward: localhost:{self.local_port} -> localhost:{self.remote_port}")
            
            # Start server on local port
            server = await asyncio.start_server(
                self._forward_connection,
                'localhost',
                self.local_port
            )
            
            self._running = True
            self._log_output("STDOUT", f"Port forwarding active on localhost:{self.local_port}")
            
            # Keep server running until stop event
            async with server:
                while not self._stop_event.is_set():
                    await asyncio.sleep(1)
        
        except Exception as e:
            self._log_output("STDERR", f"SSH tunnel error: {e}")
            if braas_hpc.raas_connection.is_verbose_debug():
                print(f"SSH tunnel error: {e}")
            self._running = False
            
            if self.auto_restart and not self._stop_event.is_set():
                await asyncio.sleep(5)
                await self._run_tunnel_async()
        finally:
            self._log_output("STDOUT", "Port forwarding stopped")
            await self._cleanup_connections()
    
    async def _cleanup_connections(self):
        """Clean up SSH connections."""
        if self._dest_conn:
            try:
                self._dest_conn.close()
                await self._dest_conn.wait_closed()
            except:
                pass
            self._dest_conn = None
            
        if self._jump_conn:
            try:
                self._jump_conn.close()
                await self._jump_conn.wait_closed()
            except:
                pass
            self._jump_conn = None
    
    def _run_event_loop(self):
        """Run the asyncio event loop in a thread."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._run_tunnel_async())
        finally:
            self._loop.close()
    
    def start(self):
        """Start the SSH tunnel in a background thread."""
        print(f"[{self.__class__.__name__}] Starting AsyncSSH tunnel: {self.jump_host} -> {self.user_host}")
        print(f"[{self.__class__.__name__}] Port forwarding: localhost:{self.local_port} -> localhost:{self.remote_port}")
        
        if self._thread and self._thread.is_alive():
            print(f"[{self.__class__.__name__}] SSH tunnel already running")
            if braas_hpc.raas_connection.is_verbose_debug():
                print("SSH tunnel already running")
            return
        
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_event_loop, daemon=True)
        self._thread.start()
        
        # Give it a moment to establish connection
        time.sleep(1)
        print(f"[{self.__class__.__name__}] AsyncSSH tunnel started (background thread)")
    
    def stop(self):
        """Stop the SSH tunnel."""
        print(f"[{self.__class__.__name__}] Stopping AsyncSSH tunnel")
        
        if braas_hpc.raas_connection.is_verbose_debug():
            print("Stopping SSH tunnel")
        
        self._stop_event.set()
        self._running = False
        
        if self._loop and not self._loop.is_closed():
            try:
                # Schedule cleanup in the loop
                asyncio.run_coroutine_threadsafe(self._cleanup_connections(), self._loop)
            except:
                pass
        
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None
    
    def is_running(self) -> bool:
        """Check if the tunnel is currently running."""
        return self._running and self._thread and self._thread.is_alive()


class SSHTunnelParamikoJump:
    """
    SSH tunnel through a jump host using Paramiko.
    Creates an SSH tunnel with port forwarding via a proxy jump (bastion host).
    - Uses Paramiko for SSH connections instead of subprocess
    - Supports authentication via key file or password
    - Runs tunnel in background thread
    - Automatic reconnection support
    
    Example usage:
        # Using key file authentication
        tunnel = SSHTunnelParamikoJump(
            user_host="user@destination-host.com",
            jump_host="user@bastion-host.com",
            local_port=8080,
            remote_port=80,
            identity_file="/path/to/private/key",
            key_password="key_passphrase",  # Optional
            auto_restart=True
        )
        tunnel.start()
        
        # Using password authentication
        tunnel = SSHTunnelParamikoJump(
            user_host="user@destination-host.com",
            jump_host="user@bastion-host.com",
            local_port=8080,
            remote_port=80,
            password="your_password",
            auto_restart=False
        )
        tunnel.start()
        
        # Check if running
        if tunnel.is_running():
            print("Tunnel is active")
        
        # Stop the tunnel
        tunnel.stop()
    """
    def __init__(
        self,
        user_host: str,                 # e.g. "user@remote-host" (final destination)
        jump_host: str,                 # e.g. "user@jump-host" (intermediate host)
        local_port: int,
        remote_port: int,
        identity_file: str | None = None,
        key_password: str | None = None,
        password: str | None = None,
        auto_restart: bool = False
    ):
        self.user_host = user_host
        self.jump_host = jump_host
        self.local_port = int(local_port)
        self.remote_port = int(remote_port)
        self.identity_file = identity_file
        self.key_password = key_password
        self.password = password
        self.auto_restart = auto_restart
        
        # Parse user and host from strings
        self._parse_hosts()
        
        # Threading and connection state
        self._thread = None
        self._stop_event = threading.Event()
        self._running = False
        self._jump_client = None
        self._dest_client = None
        self._transport = None
        
        # Output capture for debugging
        self._stdout_buffer = []
        self._stderr_buffer = []
        self._max_buffer_lines = 100  # Keep last 100 lines
        
    def _parse_hosts(self):
        """Parse username and hostname from user@host strings."""
        # Parse jump host
        if self.jump_host:
            if '@' in self.jump_host:
                self.jump_user, self.jump_hostname = self.jump_host.split('@', 1)
            else:
                self.jump_user = os.getenv('USER', 'root')
                self.jump_hostname = self.jump_host
        else:
            self.jump_user = None
            self.jump_hostname = None
            
        # Parse destination host
        if '@' in self.user_host:
            self.dest_user, self.dest_hostname = self.user_host.split('@', 1)
        else:
            self.dest_user = os.getenv('USER', 'root')
            self.dest_hostname = self.user_host
    
    def _log_output(self, stream_name: str, output: str):
        """Log output with timestamp and process info."""
        if not output:
            return
            
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        prefix = f"[{timestamp}] [{self.__class__.__name__}] [{stream_name}]"
        
        for line in output.splitlines():
            if line.strip():
                log_msg = f"{prefix}: {line}"
                print(log_msg)
                
                # Store in buffer
                if stream_name == "STDOUT":
                    self._stdout_buffer.append(line)
                    if len(self._stdout_buffer) > self._max_buffer_lines:
                        self._stdout_buffer.pop(0)
                else:
                    self._stderr_buffer.append(line)
                    if len(self._stderr_buffer) > self._max_buffer_lines:
                        self._stderr_buffer.pop(0)
    
    def get_stdout(self) -> list[str]:
        """Get captured stdout lines."""
        return self._stdout_buffer.copy()
    
    def get_stderr(self) -> list[str]:
        """Get captured stderr lines."""
        return self._stderr_buffer.copy()
    
    def print_status(self):
        """Print current status and recent output."""
        print(f"\n=== {self.__class__.__name__} Status ===")
        print(f"Running: {self.is_running()}")
        print(f"\nRecent STDOUT ({len(self._stdout_buffer)} lines):")
        for line in self._stdout_buffer[-10:]:
            print(f"  {line}")
        print(f"\nRecent STDERR ({len(self._stderr_buffer)} lines):")
        for line in self._stderr_buffer[-10:]:
            print(f"  {line}")
        print("=" * 50)
    
    def _load_key(self):
        """Load SSH key from file."""
        import paramiko
        
        if not self.identity_file:
            return None
            
        try:
            # any key type supported by Paramiko (RSA, ECDSA, Ed25519)
            return braas_hpc.raas_connection.paramiko_load_private_key(self.identity_file, self.key_password)
        except Exception as e:
            raise Exception(f"Failed to load SSH key from {self.identity_file}: {e}")
    
    def _create_ssh_client(self, hostname, username, port=22):
        """Create and connect an SSH client."""
        import paramiko
        
        ssh = paramiko.SSHClient()
        # host key verification (trust on first use, see braas_hpc.raas_connection)
        braas_hpc.raas_connection.paramiko_setup_host_keys(ssh)
        
        connect_kwargs = {
            'hostname': hostname,
            'port': port,
            'username': username,
            'look_for_keys': False,
            'allow_agent': False
        }
        
        if self.password:
            connect_kwargs['password'] = self.password
        else:
            key = self._load_key()
            if key:
                connect_kwargs['pkey'] = key
        
        ssh.connect(**connect_kwargs)
        ssh.get_transport().set_keepalive(30)
        
        return ssh
    
    def _port_forward_handler(self, channel):
        """Handle incoming connections on the local port and forward to remote."""
        import paramiko
        
        try:
            # Connect to the remote port through the destination SSH connection
            remote_channel = self._dest_client.get_transport().open_channel(
                'direct-tcpip',
                ('localhost', self.remote_port),
                ('localhost', 0)
            )
            
            # Bidirectional forwarding
            while not self._stop_event.is_set():
                import select
                r, w, x = select.select([channel, remote_channel], [], [], 1.0)
                
                if channel in r:
                    data = channel.recv(1024)
                    if len(data) == 0:
                        break
                    remote_channel.send(data)
                
                if remote_channel in r:
                    data = remote_channel.recv(1024)
                    if len(data) == 0:
                        break
                    channel.send(data)
                    
            channel.close()
            remote_channel.close()
        except Exception as e:
            if braas_hpc.raas_connection.is_verbose_debug():
                print(f"Port forwarding error: {e}")
    
    def _run_tunnel(self):
        """Main tunnel loop running in background thread."""
        import paramiko
        
        try:
            # Handle direct connection (no jump host) vs jump host connection
            if self.jump_hostname:
                # Connect to jump host
                self._log_output("STDOUT", f"Connecting to jump host: {self.jump_hostname}")
                if braas_hpc.raas_connection.is_verbose_debug():
                    print(f"Connecting to jump host: {self.jump_hostname}")
                
                self._jump_client = self._create_ssh_client(self.jump_hostname, self.jump_user)
                self._log_output("STDOUT", f"Connected to jump host: {self.jump_hostname}")
                
                # Create tunnel through jump host to destination
                self._log_output("STDOUT", f"Creating tunnel to destination: {self.dest_hostname}")
                if braas_hpc.raas_connection.is_verbose_debug():
                    print(f"Creating tunnel to destination: {self.dest_hostname}")
                
                jump_transport = self._jump_client.get_transport()
                dest_addr = (self.dest_hostname, 22)
                local_addr = ('localhost', 0)
                jump_channel = jump_transport.open_channel('direct-tcpip', dest_addr, local_addr)
                
                # Connect to destination through the jump host channel
                self._dest_client = paramiko.SSHClient()
                braas_hpc.raas_connection.paramiko_setup_host_keys(self._dest_client)
                
                connect_kwargs = {
                    'username': self.dest_user,
                    'look_for_keys': False,
                    'allow_agent': False,
                    'sock': jump_channel
                }
                
                if self.password:
                    connect_kwargs['password'] = self.password
                else:
                    key = self._load_key()
                    if key:
                        connect_kwargs['pkey'] = key
                
                self._dest_client.connect(self.dest_hostname, **connect_kwargs)
                self._dest_client.get_transport().set_keepalive(30)
                self._log_output("STDOUT", f"Connected to destination: {self.dest_hostname}")
            else:
                # Direct connection without jump host
                self._log_output("STDOUT", f"Connecting directly to: {self.dest_hostname}")
                if braas_hpc.raas_connection.is_verbose_debug():
                    print(f"Connecting directly to: {self.dest_hostname}")
                
                self._dest_client = self._create_ssh_client(self.dest_hostname, self.dest_user)
                self._log_output("STDOUT", f"Connected directly to: {self.dest_hostname}")

            # Set up local port forwarding
            self._log_output("STDOUT", f"Setting up port forward: localhost:{self.local_port} -> localhost:{self.remote_port}")
            if braas_hpc.raas_connection.is_verbose_debug():
                print(f"Setting up port forward: localhost:{self.local_port} -> localhost:{self.remote_port}")
            
            # Create local server socket
            import socket
            server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server_socket.bind(('localhost', self.local_port))
            server_socket.listen(5)
            server_socket.settimeout(1.0)  # Allow checking stop event
            
            self._running = True
            self._log_output("STDOUT", f"Port forwarding active on localhost:{self.local_port}")
            
            # Accept connections and forward them
            while not self._stop_event.is_set():
                try:
                    client_socket, addr = server_socket.accept()
                    self._log_output("STDOUT", f"Accepted connection from {addr}")
                    if braas_hpc.raas_connection.is_verbose_debug():
                        print(f"Accepted connection from {addr}")
                    
                    # Handle this connection in the same thread (simple version)
                    # For production, you might want to spawn a new thread per connection
                    channel = self._dest_client.get_transport().open_channel(
                        'direct-tcpip',
                        ('localhost', self.remote_port),
                        ('localhost', 0)
                    )
                    
                    # Simple bidirectional forwarding
                    def forward(src, dst):
                        try:
                            while not self._stop_event.is_set():
                                data = src.recv(1024)
                                if len(data) == 0:
                                    break
                                dst.send(data)
                        except:
                            pass
                        finally:
                            src.close()
                            dst.close()
                    
                    # Forward in both directions using threads
                    t1 = threading.Thread(target=forward, args=(client_socket, channel))
                    t2 = threading.Thread(target=forward, args=(channel, client_socket))
                    t1.daemon = True
                    t2.daemon = True
                    t1.start()
                    t2.start()
                    
                except socket.timeout:
                    continue
                except Exception as e:
                    self._log_output("STDERR", f"Connection accept error: {e}")
                    if not self._stop_event.is_set() and braas_hpc.raas_connection.is_verbose_debug():
                        print(f"Connection accept error: {e}")
            
            server_socket.close()
            self._log_output("STDOUT", "Port forwarding stopped")
            
        except Exception as e:
            self._log_output("STDERR", f"SSH tunnel error: {e}")
            if braas_hpc.raas_connection.is_verbose_debug():
                print(f"SSH tunnel error: {e}")
            self._running = False
            
            if self.auto_restart and not self._stop_event.is_set():
                time.sleep(5)
                self._run_tunnel()
        finally:
            self._cleanup_connections()
    
    def _cleanup_connections(self):
        """Clean up SSH connections."""
        if self._dest_client:
            try:
                self._dest_client.close()
            except:
                pass
            self._dest_client = None
            
        if self._jump_client:
            try:
                self._jump_client.close()
            except:
                pass
            self._jump_client = None
    
    def start(self):
        """Start the SSH tunnel in a background thread."""
        print(f"[{self.__class__.__name__}] Starting Paramiko tunnel: {self.jump_host} -> {self.user_host}")
        print(f"[{self.__class__.__name__}] Port forwarding: localhost:{self.local_port} -> localhost:{self.remote_port}")
        
        if self._thread and self._thread.is_alive():
            print(f"[{self.__class__.__name__}] SSH tunnel already running")
            if braas_hpc.raas_connection.is_verbose_debug():
                print("SSH tunnel already running")
            return
        
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_tunnel, daemon=True)
        self._thread.start()
        
        # Give it a moment to establish connection
        time.sleep(1)
        print(f"[{self.__class__.__name__}] Paramiko tunnel started (background thread)")
    
    def stop(self):
        """Stop the SSH tunnel."""
        print(f"[{self.__class__.__name__}] Stopping Paramiko tunnel")
        
        if braas_hpc.raas_connection.is_verbose_debug():
            print("Stopping SSH tunnel")
            print("Stopping SSH tunnel")
        
        self._stop_event.set()
        self._running = False
        self._cleanup_connections()
        
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None
    
    def is_running(self) -> bool:
        """Check if the tunnel is currently running."""
        return self._running and self._thread and self._thread.is_alive()


#############################################################################
# Remote command + port forwarding with Paramiko / AsyncSSH
#
# Equivalents of SSHCommand / SSHCommandJump (system ssh) for the SSH
# libraries: the command (the interactive server) runs on the login node
# (srun into the job) or, with a jump target, on the compute node reached
# through the login node, and localhost:local_port is forwarded to
# forward_host:remote_port as seen from the host the command runs on.
#############################################################################

class _CommandTunnelBase:
    """Common part of the Paramiko / AsyncSSH command tunnels: background
    thread, output buffers and status (is_running / exit_info)."""

    def __init__(self, login_host, username, local_port, forward_host, remote_port, command,
                 target_host=None, identity_file=None, key_password=None, password=None, port=22):
        self.login_host = login_host
        self.username = username
        self.local_port = int(local_port)
        self.forward_host = forward_host
        self.remote_port = int(remote_port)
        self.command = command
        self.target_host = target_host
        self.identity_file = identity_file
        self.key_password = key_password
        self.password = password
        self.port = port

        self._thread = None
        self._stop_event = threading.Event()
        self._running = False
        self._exit_reason = None
        self._exit_code = None

        self._stdout_buffer = []
        self._stderr_buffer = []
        self._max_buffer_lines = 100

    def _log_output(self, stream_name: str, output: str):
        if not output:
            return
        prefix = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] [{self.__class__.__name__}] [{stream_name}]"
        for line in output.splitlines():
            if line.strip():
                print(f"{prefix}: {line}")
                buffer = self._stdout_buffer if stream_name == "STDOUT" else self._stderr_buffer
                buffer.append(line)
                if len(buffer) > self._max_buffer_lines:
                    buffer.pop(0)

    def get_stdout(self) -> list[str]:
        return self._stdout_buffer.copy()

    def get_stderr(self) -> list[str]:
        return self._stderr_buffer.copy()

    def _describe(self):
        where = f"{self.target_host} (via {self.login_host})" if self.target_host else self.login_host
        return f"{where}, forwarding localhost:{self.local_port} -> {self.forward_host}:{self.remote_port}"

    def start(self):
        """Start connecting, the command and the forwarding in a background thread."""
        print(f"[{self.__class__.__name__}] Starting: {self._describe()}")
        print(f"[{self.__class__.__name__}] Command: {self.command}")
        if self._thread and self._thread.is_alive():
            print(f"[{self.__class__.__name__}] Already running")
            return
        self._stop_event.clear()
        self._running = False
        self._exit_reason = None
        self._exit_code = None
        self._thread = threading.Thread(target=self._thread_main, daemon=True)
        self._thread.start()

    def _thread_main(self):
        raise NotImplementedError

    def _set_exit(self, reason):
        if self._exit_reason is None:
            self._exit_reason = reason
            print(f"[{self.__class__.__name__}] {reason}")

    def is_running(self) -> bool:
        """True when the command runs and the local port is forwarded."""
        return bool(self._running and self._thread and self._thread.is_alive())

    def is_forwarding(self) -> bool:
        """True when the local port is forwarded (set once it is listening)."""
        return self.is_running()

    def exit_info(self) -> str | None:
        """Return why the command is not running, None while it starts or runs."""
        if self._thread is not None and self._thread.is_alive():
            return None
        if self._exit_reason:
            return self._exit_reason
        return "not running"


class SSHCommandTunnelParamiko(_CommandTunnelBase):
    """Remote command + local port forwarding with Paramiko.

    ``login_client`` is an already connected Paramiko client to the login node
    (e.g. the BRaaS-HPC session connection, needed with 2FA); it is used and
    left open. Without it, a connection is opened with the given credentials.
    """

    def __init__(self, *args, login_client=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._login_client = login_client
        self._owned_clients = []
        self._cmd_chan = None
        self._server_socket = None
        self._connections = []
        self._lock = threading.Lock()

    def _new_client(self, hostname, sock=None):
        import paramiko

        client = paramiko.SSHClient()
        # host key verification (trust on first use, see braas_hpc.raas_connection)
        braas_hpc.raas_connection.paramiko_setup_host_keys(client)

        connect_kwargs = {
            'hostname': hostname,
            'port': self.port,
            'username': self.username,
            'look_for_keys': False,
            'allow_agent': False,
        }
        if sock is not None:
            connect_kwargs['sock'] = sock
        if self.password:
            connect_kwargs['password'] = self.password
        elif self.identity_file:
            connect_kwargs['pkey'] = braas_hpc.raas_connection.paramiko_load_private_key(self.identity_file, self.key_password)

        self._owned_clients.append(client)
        client.connect(**connect_kwargs)
        client.get_transport().set_keepalive(30)
        return client

    def _drain(self, chan):
        try:
            while chan.recv_ready():
                self._log_output("STDOUT", chan.recv(65536).decode('utf-8', 'replace'))
            while chan.recv_stderr_ready():
                self._log_output("STDERR", chan.recv_stderr(65536).decode('utf-8', 'replace'))
        except Exception:
            pass

    def _pump(self, src, dst):
        try:
            while not self._stop_event.is_set():
                data = src.recv(65536)
                if not data:
                    break
                dst.sendall(data)
        except Exception:
            pass
        finally:
            for s in (src, dst):
                try:
                    s.close()
                except Exception:
                    pass

    def _forward(self, client_socket, addr, transport):
        try:
            channel = transport.open_channel('direct-tcpip', (self.forward_host, self.remote_port), addr)
        except Exception as e:
            self._log_output("STDERR", f"Port forwarding to {self.forward_host}:{self.remote_port} failed: {e}")
            client_socket.close()
            return
        with self._lock:
            self._connections += [client_socket, channel]
        for src, dst in ((client_socket, channel), (channel, client_socket)):
            threading.Thread(target=self._pump, args=(src, dst), daemon=True).start()

    def _thread_main(self):
        try:
            if self._login_client is not None:
                login = self._login_client
            else:
                login = self._new_client(self.login_host)

            if self.target_host:
                # ProxyJump: SSH to the compute node through the login node
                jump_channel = login.get_transport().open_channel(
                    'direct-tcpip', (self.target_host, self.port), ('127.0.0.1', 0))
                target = self._new_client(self.target_host, sock=jump_channel)
            else:
                target = login

            transport = target.get_transport()

            cmd_chan = transport.open_session()
            cmd_chan.exec_command(self.command)
            self._cmd_chan = cmd_chan

            server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._server_socket = server_socket
            server_socket.bind(('127.0.0.1', self.local_port))
            server_socket.listen(5)
            server_socket.settimeout(0.5)

            self._running = True
            print(f"[{self.__class__.__name__}] Running: {self._describe()}")

            while not self._stop_event.is_set():
                self._drain(cmd_chan)
                if cmd_chan.exit_status_ready():
                    self._drain(cmd_chan)
                    self._exit_code = cmd_chan.recv_exit_status()
                    self._set_exit(f"remote command exited with code {self._exit_code}")
                    break
                if not transport.is_active():
                    self._set_exit("SSH connection closed")
                    break
                try:
                    client_socket, addr = server_socket.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                self._forward(client_socket, addr, transport)

        except Exception as e:
            self._log_output("STDERR", f"SSH error: {e}")
            self._set_exit(f"{e.__class__.__name__}: {e}")
        finally:
            self._running = False
            self._close_all()
            if self._stop_event.is_set():
                self._set_exit("stopped")

    def _close_all(self):
        with self._lock:
            resources = [self._server_socket, self._cmd_chan] + self._connections
            self._connections = []
        self._server_socket = None
        self._cmd_chan = None
        for r in resources:
            if r is not None:
                try:
                    r.close()
                except Exception:
                    pass
        # The connections opened here (not a borrowed login client)
        for client in reversed(self._owned_clients):
            try:
                client.close()
            except Exception:
                pass
        self._owned_clients = []

    def stop(self):
        print(f"[{self.__class__.__name__}] Stopping")
        self._stop_event.set()
        self._running = False
        self._close_all()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=5)
        self._thread = None


class SSHCommandTunnelAsyncSSH(_CommandTunnelBase):
    """Remote command + local port forwarding with AsyncSSH.

    Runs its own event loop in a background thread (the add-on's event loop
    does not run continuously), so it opens its own connections with the
    given credentials.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._loop = None

    def _auth_kwargs(self):
        import asyncssh

        if self.password:
            return {'password': self.password}
        if self.identity_file:
            if self.key_password:
                return {'client_keys': [asyncssh.read_private_key(self.identity_file, passphrase=self.key_password)]}
            return {'client_keys': [self.identity_file]}
        return {}

    async def _read_stream(self, stream, name):
        try:
            async for line in stream:
                self._log_output(name, line)
        except Exception:
            pass

    async def _main(self):
        import asyncssh

        conns = []
        listener = None
        process = None
        readers = []
        try:
            options = braas_hpc.raas_connection.asyncssh_host_key_options()
            auth = self._auth_kwargs()

            login = await asyncssh.connect(self.login_host, port=self.port, username=self.username, **auth, **options)
            conns.append(login)

            if self.target_host:
                # ProxyJump: SSH to the compute node through the login node
                target = await login.connect_ssh(self.target_host, port=self.port, username=self.username, **auth, **options)
                conns.append(target)
            else:
                target = login

            process = await target.create_process(self.command)
            readers = [asyncio.ensure_future(self._read_stream(process.stdout, "STDOUT")),
                       asyncio.ensure_future(self._read_stream(process.stderr, "STDERR"))]

            listener = await target.forward_local_port('127.0.0.1', self.local_port, self.forward_host, self.remote_port)

            self._running = True
            print(f"[{self.__class__.__name__}] Running: {self._describe()}")

            while not self._stop_event.is_set():
                if process.exit_status is not None or process.exit_signal is not None:
                    await asyncio.sleep(0.2)  # let the readers catch the last output
                    self._exit_code = process.exit_status
                    self._set_exit(f"remote command exited with code {process.exit_status}")
                    break
                if target.is_closed():
                    self._set_exit("SSH connection closed")
                    break
                await asyncio.sleep(0.2)

        except Exception as e:
            if isinstance(e, asyncssh.HostKeyNotVerifiable):
                e = Exception(braas_hpc.raas_connection.host_key_mismatch_message(self.target_host or self.login_host))
            self._log_output("STDERR", f"SSH error: {e}")
            self._set_exit(f"{e.__class__.__name__}: {e}")
        finally:
            self._running = False
            if listener is not None:
                listener.close()
            if process is not None:
                try:
                    process.close()
                except Exception:
                    pass
            for reader in readers:
                reader.cancel()
            if readers:
                await asyncio.gather(*readers, return_exceptions=True)
            for conn in reversed(conns):
                try:
                    conn.close()
                    await conn.wait_closed()
                except Exception:
                    pass
            if self._stop_event.is_set():
                self._set_exit("stopped")

    def _thread_main(self):
        loop = asyncio.new_event_loop()
        self._loop = loop
        try:
            loop.run_until_complete(self._main())
        except Exception as e:
            self._set_exit(f"{e.__class__.__name__}: {e}")
        finally:
            self._running = False
            try:
                loop.close()
            except Exception:
                pass
            self._loop = None

    def stop(self):
        print(f"[{self.__class__.__name__}] Stopping")
        self._stop_event.set()
        self._running = False
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=5)
        self._thread = None


#############################################################################
def _user_host(username, host):
    """Return "user@host" for the system ssh (host unchanged without a user or if it has one)."""
    if username and '@' not in str(host):
        return f'{username}@{host}'
    return str(host)


class RaasInteractiveSession:
    """The interactive server process of this Blender session: the remote command
    that starts the server plus the forwarding of localhost:<port> to it.

    ``ssh_command_proc`` is used when the server is started from the login node
    (srun into the job), ``ssh_command_jump_proc`` when it is started on the
    compute node through the login node (SSH ProxyJump). The session holds no
    Blender data (it is shared by all scenes and survives loading another
    .blend file); it is closed when Blender exits or the add-on is disabled.
    """
    def __init__(self):
        self.ssh_tunnel_proc = None
        self.ssh_tunnel_paramiko_jump = None
        self.ssh_tunnel_asyncssh_jump = None
        self.ssh_command_proc = None
        self.ssh_command_jump_proc = None
        # node and local port of the running server (shown in the UI)
        self.node = None
        self.local_port = None

    def active_command(self):
        """Return the command process of the session (None if there is none)."""
        return self.ssh_command_jump_proc or self.ssh_command_proc

    def is_running(self) -> bool:
        """True if the interactive server command is running."""
        proc = self.active_command()
        try:
            return bool(proc is not None and proc.is_running())
        except Exception:
            return False

    def create_ssh_command(self, key_file, key_password, password, destination, node, local_port, remote_port, command, ssh_library='SYSTEM', auto_restart=False,
                           username=None, login_client=None, extra_ssh_opts=None):
        """create_ssh_command - Start the server command on the login node with a tunnel

        Runs ``command`` on ``destination`` (the login node; the command starts
        the server in the job with srun) and forwards localhost:local_port to
        node:remote_port as seen from the login node - like
        ``ssh -L local_port:node:remote_port destination command``.

        Args:
            key_file: Path to SSH private key file
            key_password: Password for encrypted key file (optional)
            password: Password for password-based auth (optional)
            destination: Login host (format: host or user@host for 'SYSTEM')
            node: Host the port is forwarded to (the compute node)
            local_port: Local port for tunnel
            remote_port: Remote port to forward to
            command: Command to execute on the login node
            ssh_library: 'SYSTEM' (OpenSSH), 'PARAMIKO', or 'ASYNCSSH'
            auto_restart: Whether to automatically restart on connection failure ('SYSTEM' only)
            username: Login name (for 'SYSTEM' it is added as user@host; without it the OpenSSH configuration is used)
            login_client: Connected Paramiko client to the login node to use (e.g. with 2FA)
            extra_ssh_opts: Extra options of the system ssh ('SYSTEM' only), e.g. ['-o', 'BatchMode=yes'] with 2FA
        """
        print(f"[RaasInteractiveSession] Creating SSH command+tunnel to {destination} using {ssh_library}")
        print(f"[RaasInteractiveSession] Port forwarding: localhost:{local_port} -> {node}:{remote_port}")
        print(f"[RaasInteractiveSession] Command: {command}")

        self.close_all()

        if ssh_library == 'SYSTEM':
            # Use native OpenSSH implementation
            self.ssh_command_proc = SSHCommand(
                user_host=_user_host(username, destination),
                local_port=local_port,
                remote_host=node,
                remote_port=remote_port,
                command=command,
                identity_file=key_file,
                extra_ssh_opts=list(extra_ssh_opts or []),
                auto_restart=auto_restart
            )
        elif ssh_library == 'PARAMIKO':
            self.ssh_command_proc = SSHCommandTunnelParamiko(
                destination, username, local_port, node, remote_port, command,
                identity_file=key_file, key_password=key_password, password=password,
                login_client=login_client
            )
        elif ssh_library == 'ASYNCSSH':
            self.ssh_command_proc = SSHCommandTunnelAsyncSSH(
                destination, username, local_port, node, remote_port, command,
                identity_file=key_file, key_password=key_password, password=password
            )
        else:
            raise ValueError(f"Unknown SSH library: {ssh_library}")

        self.node = node
        self.local_port = int(local_port)

        # Start the command process (it will keep running in background)
        self.ssh_command_proc.start()
        print(f"[RaasInteractiveSession] SSH command+tunnel started")

    def close_ssh_command(self):
        """close_ssh_command - Stop/kill the running SSH command process"""

        if not self.ssh_command_proc is None:
            print(f"[RaasInteractiveSession] Stopping SSH command process")
            self.ssh_command_proc.stop()
            self.ssh_command_proc = None

    def create_ssh_command_jump(self, key_file, key_password, password, jump_host, destination, node, local_port, remote_port, command, ssh_library='SYSTEM', auto_restart=False,
                                username=None, login_client=None, extra_ssh_opts=None):
        """create_ssh_command_jump - Start the server command on the compute node through a jump host

        Runs ``command`` on ``destination`` (the compute node) reached through
        ``jump_host`` (the login node) and forwards localhost:local_port to
        node:remote_port as seen from the compute node (``node`` is usually
        'localhost') - like ``ssh -J jump_host -L local_port:node:remote_port destination command``.

        Args:
            key_file: Path to SSH private key file
            key_password: Password for encrypted key file (optional)
            password: Password for password-based auth (optional)
            jump_host: Jump/bastion host (the login node)
            destination: Final destination host (the compute node)
            node: Host the port is forwarded to, as seen from destination (usually 'localhost')
            local_port: Local port for tunnel
            remote_port: Remote port to forward to
            command: Command to execute on the compute node
            ssh_library: 'SYSTEM' (OpenSSH), 'PARAMIKO', or 'ASYNCSSH'
            auto_restart: Whether to automatically restart on connection failure ('SYSTEM' only)
            username: Login name (for 'SYSTEM' it is added as user@host; without it the OpenSSH configuration is used)
            login_client: Connected Paramiko client to the jump host to use (e.g. with 2FA)
            extra_ssh_opts: Extra options of the system ssh ('SYSTEM' only), e.g. ['-o', 'BatchMode=yes'] with 2FA
        """
        print(f"[RaasInteractiveSession] Creating SSH command+tunnel with jump: {jump_host} -> {destination} using {ssh_library}")
        print(f"[RaasInteractiveSession] Port forwarding: localhost:{local_port} -> {node}:{remote_port}")
        print(f"[RaasInteractiveSession] Command: {command}")

        self.close_all()

        if ssh_library == 'SYSTEM':
            # Use native OpenSSH implementation with ProxyJump
            self.ssh_command_jump_proc = SSHCommandJump(
                user_host=_user_host(username, destination),
                jump_host=_user_host(username, jump_host),
                local_port=local_port,
                remote_port=remote_port,
                command=command,
                identity_file=key_file,
                extra_ssh_opts=list(extra_ssh_opts or []),
                auto_restart=auto_restart
            )
        elif ssh_library == 'PARAMIKO':
            self.ssh_command_jump_proc = SSHCommandTunnelParamiko(
                jump_host, username, local_port, node, remote_port, command,
                target_host=destination,
                identity_file=key_file, key_password=key_password, password=password,
                login_client=login_client
            )
        elif ssh_library == 'ASYNCSSH':
            self.ssh_command_jump_proc = SSHCommandTunnelAsyncSSH(
                jump_host, username, local_port, node, remote_port, command,
                target_host=destination,
                identity_file=key_file, key_password=key_password, password=password
            )
        else:
            raise ValueError(f"Unknown SSH library: {ssh_library}")

        self.node = destination
        self.local_port = int(local_port)

        # Start the command process (it will keep running in background)
        self.ssh_command_jump_proc.start()
        print(f"[RaasInteractiveSession] SSH command+tunnel jump started")

    def close_ssh_command_jump(self):
        """close_ssh_command_jump - Stop/kill the running SSH command process with jump host"""

        if not self.ssh_command_jump_proc is None:
            print(f"[RaasInteractiveSession] Stopping SSH command jump process")
            self.ssh_command_jump_proc.stop()
            self.ssh_command_jump_proc = None

    def close_all(self):
        """Stop the command processes and tunnels of the session."""
        for close in (self.close_ssh_command, self.close_ssh_command_jump,
                      self.close_ssh_tunnel_paramiko_jump, self.close_ssh_tunnel_asyncssh_jump):
            try:
                close()
            except Exception as e:
                print(f"[RaasInteractiveSession] Error while closing: {e}")
        self.node = None
        self.local_port = None

    @staticmethod
    def is_local_port_in_use(local_port) -> bool:
        return SSHTunnel._is_port_listening('localhost', int(local_port))

    async def wait_until_running(self, local_port, timeout=20.0, settle=3.0, poll=0.25):
        """Wait until the server command runs and localhost:local_port is forwarded.

        Returns (True, '') when the command is running after ``settle`` more
        seconds (an immediately failing server script is detected), otherwise
        (False, reason) with the last output of the command. On failure the
        session is closed.
        """
        async def failure(reason):
            # give the output readers a moment to catch the last lines
            await asyncio.sleep(0.5)
            proc = self.active_command()
            lines = []
            if proc is not None:
                try:
                    lines = proc.get_stderr()[-5:] or proc.get_stdout()[-5:]
                except Exception:
                    lines = []
            self.close_all()
            if lines:
                reason += '. Last output: ' + ' | '.join(lines)
            return False, reason

        deadline = time.monotonic() + timeout
        while True:
            proc = self.active_command()
            if proc is None:
                return await failure('the SSH command was not started')
            reason = proc.exit_info()
            if reason:
                return await failure(f'the SSH command ended ({reason})')
            forwarding = proc.is_forwarding() if hasattr(proc, 'is_forwarding') else \
                (proc.is_running() and self.is_local_port_in_use(local_port))
            if forwarding:
                break
            if time.monotonic() > deadline:
                return await failure(f'the SSH command did not start within {timeout:.0f} s '
                               f'(localhost:{local_port} is not forwarded)')
            await asyncio.sleep(poll)

        # The tunnel is up; a server script that fails right away ends the command
        settle_end = time.monotonic() + settle
        while time.monotonic() < settle_end:
            await asyncio.sleep(poll)
            reason = proc.exit_info()
            if reason or not proc.is_running():
                return await failure(f'the interactive server command ended right after the start ({reason or "not running"})')

        return True, ''

    def close_ssh_tunnel(self):
        """close_ssh_tunnel - Alias for close_ssh_command for backward compatibility"""
        self.close_ssh_command()

    def create_ssh_tunnel_paramiko_jump(self, key_file, key_password, password, jump_host, destination, local_port, remote_port, auto_restart=False):
        """create_ssh_tunnel_paramiko_jump - Create SSH tunnel through jump host using Paramiko
        
        Args:
            key_file: Path to SSH private key file
            key_password: Password for encrypted key file (optional)
            password: Password for password-based auth (optional)
            jump_host: Jump/bastion host (format: user@host)
            destination: Final destination host (format: user@host)
            local_port: Local port for tunnel
            remote_port: Remote port to forward to
            auto_restart: Whether to automatically restart on connection failure
        """
        if not self.ssh_tunnel_paramiko_jump is None:
            self.ssh_tunnel_paramiko_jump.stop()
            self.ssh_tunnel_paramiko_jump = None

        self.ssh_tunnel_paramiko_jump = SSHTunnelParamikoJump(
            user_host=destination,
            jump_host=jump_host,
            local_port=local_port,
            remote_port=remote_port,
            identity_file=key_file,
            key_password=key_password,
            password=password,
            auto_restart=auto_restart
        )

        # Start the tunnel (runs in background thread)
        self.ssh_tunnel_paramiko_jump.start()

    def close_ssh_tunnel_paramiko_jump(self):
        """close_ssh_tunnel_paramiko_jump - Stop the Paramiko SSH tunnel with jump host"""

        if not self.ssh_tunnel_paramiko_jump is None:
            self.ssh_tunnel_paramiko_jump.stop()
            self.ssh_tunnel_paramiko_jump = None

    def create_ssh_tunnel_asyncssh_jump(self, key_file, key_password, password, jump_host, destination, local_port, remote_port, auto_restart=False):
        """create_ssh_tunnel_asyncssh_jump - Create SSH tunnel through jump host using AsyncSSH
        
        Args:
            key_file: Path to SSH private key file
            key_password: Password for encrypted key file (optional)
            password: Password for password-based auth (optional)
            jump_host: Jump/bastion host (format: user@host)
            destination: Final destination host (format: user@host)
            local_port: Local port for tunnel
            remote_port: Remote port to forward to
            auto_restart: Whether to automatically restart on connection failure
        """
        if not self.ssh_tunnel_asyncssh_jump is None:
            self.ssh_tunnel_asyncssh_jump.stop()
            self.ssh_tunnel_asyncssh_jump = None

        self.ssh_tunnel_asyncssh_jump = SSHTunnelAsyncSSHJump(
            user_host=destination,
            jump_host=jump_host,
            local_port=local_port,
            remote_port=remote_port,
            identity_file=key_file,
            key_password=key_password,
            password=password,
            auto_restart=auto_restart
        )

        # Start the tunnel (runs in background thread)
        self.ssh_tunnel_asyncssh_jump.start()

    def close_ssh_tunnel_asyncssh_jump(self):
        """close_ssh_tunnel_asyncssh_jump - Stop the AsyncSSH tunnel with jump host"""

        if not self.ssh_tunnel_asyncssh_jump is None:
            self.ssh_tunnel_asyncssh_jump.stop()
            self.ssh_tunnel_asyncssh_jump = None