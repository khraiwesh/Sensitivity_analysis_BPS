"""
HTTP client for SIMOD process mining service.

This module connects to a SIMOD HTTP API instance to:
1. Run process mining on event logs
2. Extract simulation parameters (JSON)
3. Get BPMN models

Example usage:
    client = SimodHttpClient("http://localhost:8880")
    json_path, bpmn_path = client.discover_from_log("event_log.xes")
    
    # Then pass json_path to your simulation pipeline
    config = SimodAdapter.from_simod_json_file(json_path)
"""

import requests
import json
from pathlib import Path
from typing import Tuple, Optional, Dict, Any
import time


class SimodHttpClient:
    """HTTP client for SIMOD discovery service"""
    
    def __init__(
        self,
        simod_url: str = "http://localhost:8880",
        timeout: int = 600,
        verify_ssl: bool = False
    ):
        """
        Initialize SIMOD HTTP client.
        
        Parameters
        ----------
        simod_url : str
            Base URL of SIMOD HTTP API (default: http://localhost:8880)
        timeout : int
            Request timeout in seconds (default: 600 = 10 minutes)
        verify_ssl : bool
            Whether to verify SSL certificates (default: False)
        """
        self.simod_url = simod_url.rstrip('/')
        self.timeout = timeout
        self.verify_ssl = verify_ssl
    
    def health_check(self) -> bool:
        """
        Check if SIMOD service is available.
        
        Returns
        -------
        bool
            True if service is reachable, False otherwise
        """
        try:
            response = requests.get(
                f"{self.simod_url}/health",
                timeout=5,
                verify=self.verify_ssl
            )
            print(f"✓ SIMOD service is available at {self.simod_url}")
            return response.status_code == 200
        except requests.ConnectionError:
            print(f"✗ Cannot connect to SIMOD at {self.simod_url}")
            return False
        except Exception as e:
            print(f"✗ SIMOD health check failed: {e}")
            return False
    
    def discover_from_log(
        self,
        event_log_path: str,
        output_dir: Optional[str] = None,
        wait_for_completion: bool = True
    ) -> Tuple[str, str]:
        """
        Run SIMOD process discovery on an event log.
        
        This sends the event log to SIMOD, which will:
        1. Discover the BPMN process model
        2. Extract simulation parameters (JSON)
        3. Return both files
        
        Parameters
        ----------
        event_log_path : str
            Path to event log file (.xes, .csv, etc.)
        output_dir : str, optional
            Directory to save discovered files. If None, uses temp dir.
        wait_for_completion : bool
            If True, poll for completion. If False, return immediately.
        
        Returns
        -------
        Tuple[str, str]
            (json_config_path, bpmn_model_path)
        
        Raises
        ------
        FileNotFoundError
            If event log file not found
        RuntimeError
            If SIMOD discovery fails
        ConnectionError
            If cannot connect to SIMOD service
        """
        
        # Validate input file
        log_path = Path(event_log_path)
        if not log_path.exists():
            raise FileNotFoundError(f"Event log not found: {event_log_path}")
        
        print(f"[SIMOD] Starting process discovery...")
        print(f"  Event log: {log_path.name}")
        
        # Prepare output directory
        if output_dir is None:
            output_dir = Path.cwd() / "simod_outputs"
        else:
            output_dir = Path(output_dir)
        
        output_dir.mkdir(parents=True, exist_ok=True)
        print(f"  Output dir: {output_dir}")
        
        try:
            # Step 1: Check service is available
            if not self.health_check():
                raise ConnectionError(
                    f"SIMOD service not available at {self.simod_url}\n"
                    f"To start SIMOD:\n"
                    f"  docker run -p 8880:80 simod-http-cors:1.0.0\n"
                    f"  OR in SimuBridge folder: docker-compose up simod"
                )
            
            # Step 2: Upload event log and start discovery
            print(f"\n[SIMOD] Uploading event log...")
            
            with open(log_path, 'rb') as f:
                files = {'log': f}
                response = requests.post(
                    f"{self.simod_url}/discover",
                    files=files,
                    timeout=self.timeout,
                    verify=self.verify_ssl
                )
            
            if response.status_code != 200 and response.status_code != 202:
                error_msg = response.text
                print(f"✗ SIMOD discovery request failed: {error_msg}")
                raise RuntimeError(f"SIMOD discovery failed: {error_msg}")
            
            result = response.json()
            request_id = result.get('request_id')
            
            print(f"✓ Discovery request submitted (ID: {request_id})")
            
            # Step 3: Poll for completion (if requested)
            if wait_for_completion:
                json_path, bpmn_path = self._wait_for_discovery(
                    request_id, output_dir
                )
            else:
                print(f"[SIMOD] Not waiting for completion (async mode)")
                json_path = output_dir / f"{request_id}_config.json"
                bpmn_path = output_dir / f"{request_id}_model.bpmn"
            
            return str(json_path), str(bpmn_path)
        
        except requests.Timeout:
            raise RuntimeError(
                f"SIMOD discovery timeout after {self.timeout}s\n"
                "Try increasing timeout for large event logs"
            )
        except requests.ConnectionError:
            raise ConnectionError(
                f"Cannot connect to SIMOD at {self.simod_url}\n"
                f"Make sure SIMOD HTTP server is running"
            )
    
    def _wait_for_discovery(
        self,
        request_id: str,
        output_dir: Path,
        poll_interval: int = 10
    ) -> Tuple[Path, Path]:
        """
        Poll SIMOD for discovery completion and download results.
        
        Parameters
        ----------
        request_id : str
            Discovery request ID from SIMOD
        output_dir : Path
            Directory to save results
        poll_interval : int
            Seconds between polls (default: 10)
        
        Returns
        -------
        Tuple[Path, Path]
            (json_config_path, bpmn_model_path)
        """
        
        print(f"\n[SIMOD] Waiting for discovery completion...")
        
        json_path = output_dir / f"{request_id}_config.json"
        bpmn_path = output_dir / f"{request_id}_model.bpmn"
        
        max_attempts = (self.timeout // poll_interval) + 1
        attempt = 0
        
        while attempt < max_attempts:
            attempt += 1
            
            try:
                # Check status
                status_response = requests.get(
                    f"{self.simod_url}/status/{request_id}",
                    timeout=10,
                    verify=self.verify_ssl
                )
                
                if status_response.status_code != 200:
                    print(f"  Status check failed: {status_response.text}")
                    time.sleep(poll_interval)
                    continue
                
                status_data = status_response.json()
                status = status_data.get('status', 'unknown')
                
                print(f"  [{attempt}] Status: {status}")
                
                if status == 'completed':
                    print(f"✓ Discovery completed!")
                    
                    # Download JSON config
                    print(f"\n[SIMOD] Downloading results...")
                    
                    json_response = requests.get(
                        f"{self.simod_url}/results/{request_id}/config.json",
                        timeout=30,
                        verify=self.verify_ssl
                    )
                    
                    bpmn_response = requests.get(
                        f"{self.simod_url}/results/{request_id}/model.bpmn",
                        timeout=30,
                        verify=self.verify_ssl
                    )
                    
                    if json_response.status_code == 200:
                        with open(json_path, 'wb') as f:
                            f.write(json_response.content)
                        print(f"✓ JSON config saved: {json_path}")
                    
                    if bpmn_response.status_code == 200:
                        with open(bpmn_path, 'wb') as f:
                            f.write(bpmn_response.content)
                        print(f"✓ BPMN model saved: {bpmn_path}")
                    
                    return json_path, bpmn_path
                
                elif status == 'failed':
                    error_msg = status_data.get('error', 'Unknown error')
                    raise RuntimeError(f"SIMOD discovery failed: {error_msg}")
                
                elif status == 'running':
                    print(f"  Processing... (attempt {attempt}/{max_attempts})")
                
                # Wait before next poll
                time.sleep(poll_interval)
            
            except requests.RequestException as e:
                print(f"  Poll error: {e}")
                time.sleep(poll_interval)
        
        # Timeout
        raise TimeoutError(
            f"SIMOD discovery did not complete within {self.timeout}s"
        )
    
    def get_miner_status(self) -> Dict[str, Any]:
        """
        Get current SIMOD mining status and queue info.
        
        Returns
        -------
        Dict[str, Any]
            Status information from SIMOD
        """
        try:
            response = requests.get(
                f"{self.simod_url}/status",
                timeout=10,
                verify=self.verify_ssl
            )
            return response.json()
        except Exception as e:
            print(f"✗ Cannot get SIMOD status: {e}")
            return {"error": str(e)}


# Example usage for testing
if __name__ == "__main__":
    # Test SIMOD connection
    client = SimodHttpClient("http://localhost:8880")
    
    # Check health
    if not client.health_check():
        print("SIMOD not available. Start with:")
        print("  docker run -p 8880:80 simod-http-cors:1.0.0")
        exit(1)
    
    # Try to discover from a sample event log
    sample_log = Path("example_data/event_logs/PurchasingExample.xes")
    
    if sample_log.exists():
        try:
            json_path, bpmn_path = client.discover_from_log(str(sample_log))
            print(f"\n✓ Discovery successful!")
            print(f"  JSON: {json_path}")
            print(f"  BPMN: {bpmn_path}")
        except Exception as e:
            print(f"✗ Discovery failed: {e}")
    else:
        print(f"Sample log not found: {sample_log}")
