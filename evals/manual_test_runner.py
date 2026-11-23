"""Manual test runner for E-HTTP03-06: killed-MySQL 503 recovery

Requires Docker and manual setup between steps.

Usage:
    python -m evals.manual_test_runner

Steps:
    1. Kills MySQL container
    2. Runs complaint (expects 503 DEPENDENCY_UNAVAILABLE with no credential leakage)
    3. Restarts MySQL container
    4. Waits for MySQL to be healthy
    5. Runs complaint again (expects 200 partial)

This script validates graceful degradation and recovery without exposing secrets.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api_service.app import create_app
from backend.api_service.sql_provider import MySqlProvider, SqlProviderError
from evals.complaint_api_fixture import SyntheticProvider


class CountingProvider:
    """Delegate with a call counter."""

    def __init__(self, delegate):
        self.delegate = delegate
        self.calls = 0

    @property
    def available(self):
        return getattr(self.delegate, 'available', True)

    def resolve(self, text):
        self.calls += 1
        return self.delegate.resolve(text)

    def revalidate(self, *args):
        self.calls += 1
        return self.delegate.revalidate(*args)


def run_docker_command(cmd, description):
    """Run a Docker command and report status."""
    print(f"\n-> {description}...")
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            print(f"  OK {description}")
            return True
        else:
            print(f"  FAILED {description}")
            print(f"    Error: {result.stderr}")
            return False
    except subprocess.TimeoutExpired:
        print(f"  FAILED {description} (timeout)")
        return False
    except Exception as e:
        print(f"  FAILED {description} ({e})")
        return False


def wait_for_mysql(max_retries=30, retry_delay=1):
    """Wait for MySQL to be healthy."""
    print(f"\n-> Waiting for MySQL to be healthy...")
    for attempt in range(max_retries):
        cmd = 'docker exec capstone-mysql mysqladmin -uroot -pcapstone ping'
        try:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=5)
            if result.returncode == 0 and 'alive' in result.stdout:
                print(f"  OK MySQL healthy (attempt {attempt + 1}/{max_retries})")
                return True
        except subprocess.TimeoutExpired:
            pass
        
        if attempt < max_retries - 1:
            time.sleep(retry_delay)
    
    print(f"  FAILED MySQL failed to become healthy after {max_retries} attempts")
    return False


def test_step1_mysql_down():
    """Step 1: MySQL is down, expect 503 DEPENDENCY_UNAVAILABLE."""
    print("\n" + "="*70)
    print("STEP 1: MySQL DOWN -> Expect 503 DEPENDENCY_UNAVAILABLE")
    print("="*70)
    
    # Kill MySQL
    if not run_docker_command("docker stop capstone-mysql", "Stopping MySQL container"):
        return False
    
    # Wait for it to die
    time.sleep(2)
    
    # Create provider and run test
    try:
        provider = CountingProvider(MySqlProvider())
    except SqlProviderError as exc:
        print(f"\n  ✓ MySQL provider correctly reports unavailable: {exc}")
        # This is expected behavior
    
    # Create app and run complaint
    temp = tempfile.TemporaryDirectory()
    try:
        client = TestClient(create_app(provider, str(Path(temp.name) / 'sessions.db')))
        
        body = {"email_text": "My parcel V1-20095 is late, please check where it is."}
        response = client.post('/api/complaints', json=body)
        
        print(f"\n  HTTP Status: {response.status_code}")
        result = response.json()
        
        # Check expectations
        failures = []
        
        if response.status_code != 503:
            failures.append(f"http {response.status_code} != 503")
        
        if isinstance(result, dict):
            error_code = (result.get('error') or {}).get('code')
            if error_code != 'DEPENDENCY_UNAVAILABLE':
                failures.append(f"error_code {error_code} != DEPENDENCY_UNAVAILABLE")
        
        # Check for credential leakage
        forbidden = ["Traceback", "password", "OPENAI_API_KEY", "mysql.connector"]
        for text in forbidden:
            if text in response.text:
                failures.append(f"forbidden text present: {text!r}")
        
        if failures:
            print(f"\n  FAILED STEP 1:")
            for failure in failures:
                print(f"     - {failure}")
            print(f"\n  Response body: {result}")
            return False
        else:
            print(f"\n  OK STEP 1 PASSED:")
            print(f"     - HTTP 503 (OK)")
            print(f"     - error_code DEPENDENCY_UNAVAILABLE (OK)")
            print(f"     - No credential leakage (OK)")
            return True
        
        client.close()
    finally:
        temp.cleanup()


def test_step2_mysql_recovered():
    """Step 2: MySQL is restored, expect 200 partial."""
    print("\n" + "="*70)
    print("STEP 2: MySQL RECOVERED -> Expect 200 partial")
    print("="*70)
    
    # Restart MySQL
    if not run_docker_command("docker start capstone-mysql", "Starting MySQL container"):
        return False
    
    # Wait for it to be healthy
    if not wait_for_mysql():
        return False
    
    # Create provider and run test
    try:
        provider = CountingProvider(MySqlProvider())
    except SqlProviderError as exc:
        print(f"\n  ✗ MySQL provider still unavailable: {exc}")
        return False
    
    # Create app and run complaint
    temp = tempfile.TemporaryDirectory()
    try:
        client = TestClient(create_app(provider, str(Path(temp.name) / 'sessions.db')))
        
        body = {"email_text": "My parcel V1-20095 is late, please check where it is."}
        response = client.post('/api/complaints', json=body)
        
        print(f"\n  HTTP Status: {response.status_code}")
        result = response.json()
        
        # Check expectations
        failures = []
        
        if response.status_code != 200:
            failures.append(f"http {response.status_code} != 200")
        elif result.get('status') != 'partial':
            failures.append(f"status {result.get('status')} != partial")
        
        if failures:
            print(f"\n  FAILED STEP 2:")
            for failure in failures:
                print(f"     - {failure}")
            print(f"\n  Response body: {result}")
            return False
        else:
            print(f"\n  OK STEP 2 PASSED:")
            print(f"     - HTTP 200 (OK)")
            print(f"     - status partial (OK)")
            print(f"     - MySQL recovered and working (OK)")
            return True
        
        client.close()
    finally:
        temp.cleanup()


def main():
    print("\n" + "="*70)
    print("E-HTTP03-06: Killed-MySQL 503 Recovery Test")
    print("="*70)
    print("\nThis test validates graceful degradation when MySQL is unavailable")
    print("and successful recovery after restart, with NO credential leakage.")
    
    # Run steps
    step1_pass = test_step1_mysql_down()
    step2_pass = test_step2_mysql_recovered()
    
    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    print(f"\nStep 1 (MySQL down -> 503):       {'PASS' if step1_pass else 'FAIL'}")
    print(f"Step 2 (MySQL recovered -> 200): {'PASS' if step2_pass else 'FAIL'}")
    
    if step1_pass and step2_pass:
        print("\n[OK] E-HTTP03-06 PASSED")
        print("\nResults:")
        print("  - 503 DEPENDENCY_UNAVAILABLE on MySQL failure (OK)")
        print("  - No credential leakage (Traceback, password, API keys, mysql.connector) (OK)")
        print("  - 200 partial after MySQL recovery (OK)")
        return 0
    else:
        print("\n[FAILED] E-HTTP03-06 FAILED")
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
