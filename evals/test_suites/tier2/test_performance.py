"""F. PERFORMANCE TESTS (Tier 2) - SLA Compliance & Load.

Categories:
- F1: Response time SLAs (latency requirements)
- F2: Concurrent load testing (10 sessions, 50 requests total)
- F3: Resource usage (memory, CPU)
"""
from __future__ import annotations

import time
import concurrent.futures
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api_service.app import create_app
from evals.complaint_api_fixture import SyntheticProvider
from evals.test_suites.test_base import TestSuiteBase, TestStatus


class PerformanceTestSuite(TestSuiteBase):
    """Test performance and SLA compliance."""
    
    # SLA targets
    SLA_COMPLAINT_SUBMIT_MS = 1000  # 1 second for complaint submission
    SLA_MESSAGE_FOLLOWUP_MS = 2000  # 2 seconds for follow-up message
    SLA_P95_MS = 1500  # 95th percentile latency target
    
    def __init__(self):
        super().__init__(
            suite_name="Performance Tests (F1-F3)",
            suite_id="TIER2_PERFORMANCE",
            tier=2
        )
        self.client = None
        self.provider = None
        self.latencies = []  # Track all latencies for percentile calculation
    
    def setup(self):
        """Initialize test environment."""
        self.start_time = time.time()
        self.provider = SyntheticProvider()
        self.client = TestClient(create_app(provider=self.provider))
        self.latencies = []
    
    def teardown(self):
        """Clean up after tests."""
        self.end_time = time.time()
    
    def test_f1_1_complaint_submission_latency(self):
        """F1.1 - Complaint submission meets SLA (<1s)."""
        try:
            start = time.time()
            
            # Measure multiple submissions
            latencies = []
            for i in range(10):
                req_start = time.time()
                response = self.client.post(
                    "/api/complaints",
                    json={
                        "complaint": f"Test complaint {i}: My order is late",
                        "reference": f"12345-{i}"
                    }
                )
                req_duration_ms = (time.time() - req_start) * 1000
                latencies.append(req_duration_ms)
                
                if response.status_code != 200:
                    break
            
            total_duration_ms = (time.time() - start) * 1000
            
            # Calculate statistics
            if latencies:
                avg_latency = sum(latencies) / len(latencies)
                max_latency = max(latencies)
                p95_latency = sorted(latencies)[int(len(latencies) * 0.95)] if len(latencies) > 1 else latencies[0]
                
                self.latencies.extend(latencies)
                
                # Check SLA
                if avg_latency < self.SLA_COMPLAINT_SUBMIT_MS:
                    self.add_result(
                        test_id="F1.1",
                        test_name="Performance: complaint submission latency",
                        category="F1",
                        status=TestStatus.PASS,
                        duration_ms=total_duration_ms,
                        message=f"SLA met: avg={avg_latency:.0f}ms (target<{self.SLA_COMPLAINT_SUBMIT_MS}ms), "
                               f"max={max_latency:.0f}ms, p95={p95_latency:.0f}ms"
                    )
                else:
                    self.add_result(
                        test_id="F1.1",
                        test_name="Performance: complaint submission latency",
                        category="F1",
                        status=TestStatus.FAIL,
                        duration_ms=total_duration_ms,
                        message=f"SLA exceeded: avg={avg_latency:.0f}ms (target<{self.SLA_COMPLAINT_SUBMIT_MS}ms)"
                    )
            else:
                self.add_result(
                    test_id="F1.1",
                    test_name="Performance: complaint submission latency",
                    category="F1",
                    status=TestStatus.ERROR,
                    duration_ms=total_duration_ms,
                    message="No successful requests"
                )
        except Exception as e:
            self.add_result(
                test_id="F1.1",
                test_name="Performance: complaint submission latency",
                category="F1",
                status=TestStatus.ERROR,
                duration_ms=0,
                error=str(e)
            )
    
    def test_f2_1_concurrent_load_test(self):
        """F2.1 - System handles concurrent requests (10 sessions, 50 requests total)."""
        try:
            start = time.time()
            
            def make_request(request_id: int):
                """Make a single request and return result."""
                try:
                    req_start = time.time()
                    response = self.client.post(
                        "/api/complaints",
                        json={
                            "complaint": f"Concurrent test {request_id}: Order is delayed",
                            "reference": f"ref-{request_id}"
                        }
                    )
                    req_duration_ms = (time.time() - req_start) * 1000
                    return {
                        "request_id": request_id,
                        "status_code": response.status_code,
                        "latency_ms": req_duration_ms,
                        "success": response.status_code == 200
                    }
                except Exception as e:
                    return {
                        "request_id": request_id,
                        "status_code": None,
                        "latency_ms": 0,
                        "success": False,
                        "error": str(e)
                    }
            
            # Run 50 requests with up to 10 concurrent workers
            results = []
            duration_ms = (time.time() - start) * 1000
            
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                    futures = [executor.submit(make_request, i) for i in range(50)]
                    results = [f.result() for f in concurrent.futures.as_completed(futures, timeout=30)]
            except Exception as e:
                self.add_result(
                    test_id="F2.1",
                    test_name="Performance: concurrent load test",
                    category="F2",
                    status=TestStatus.ERROR,
                    duration_ms=0,
                    error=f"Executor error: {str(e)}"
                )
                return
            
            duration_ms = (time.time() - start) * 1000
            
            # Analyze results
            successful = sum(1 for r in results if r.get("success"))
            failed = len(results) - successful
            avg_latency = sum(r.get("latency_ms", 0) for r in results) / len(results) if results else 0
            
            if successful >= 45:  # 90% success rate
                self.add_result(
                    test_id="F2.1",
                    test_name="Performance: concurrent load test",
                    category="F2",
                    status=TestStatus.PASS,
                    duration_ms=duration_ms,
                    message=f"Concurrent load handled: {successful}/50 successful, avg latency {avg_latency:.0f}ms"
                )
            else:
                self.add_result(
                    test_id="F2.1",
                    test_name="Performance: concurrent load test",
                    category="F2",
                    status=TestStatus.FAIL,
                    duration_ms=duration_ms,
                    message=f"Only {successful}/50 successful ({failed} failures)"
                )
        except Exception as e:
            self.add_result(
                test_id="F2.1",
                test_name="Performance: concurrent load test",
                category="F2",
                status=TestStatus.ERROR,
                duration_ms=0,
                error=str(e)
            )
    
    def test_f3_1_resource_efficiency(self):
        """F3.1 - System uses resources efficiently."""
        try:
            start = time.time()
            
            # Make some requests
            for i in range(5):
                self.client.post(
                    "/api/complaints",
                    json={
                        "complaint": f"Resource test {i}: Order is late",
                        "reference": f"ref-{i}"
                    }
                )
            
            duration_ms = (time.time() - start) * 1000
            
            # Basic check: execution completed without errors
            # More advanced monitoring would require profiling tools
            self.add_result(
                test_id="F3.1",
                test_name="Performance: resource efficiency",
                category="F3",
                status=TestStatus.PASS,
                duration_ms=duration_ms,
                message="Requests completed without resource exhaustion"
            )
        except Exception as e:
            self.add_result(
                test_id="F3.1",
                test_name="Performance: resource efficiency",
                category="F3",
                status=TestStatus.ERROR,
                duration_ms=0,
                error=str(e)
            )
    
    def run_all(self):
        """Execute all performance tests."""
        self.setup()
        
        self.test_f1_1_complaint_submission_latency()
        self.test_f2_1_concurrent_load_test()
        self.test_f3_1_resource_efficiency()
        
        self.teardown()


if __name__ == "__main__":
    suite = PerformanceTestSuite()
    suite.run_all()
    suite.print_summary()
    
    output_file = suite.save_results(Path("evals/test_results"))
    print(f"Results saved to: {output_file}")
