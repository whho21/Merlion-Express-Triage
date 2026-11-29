"""Tier 2 Test Runner - Comprehensive coverage for release quality.

Runs all Tier 2 test suites:
- Integration Tests (B1-B4): Component interactions
- System Tests (C2-C4): Error recovery, negative cases, consistency
- Performance Tests (F1-F3): Response time, load, resources

Usage:
    python -m evals.test_suites.tier2.run_tier2_tests
    python -m evals.test_suites.tier2.run_tier2_tests --suite integration
    python -m evals.test_suites.tier2.run_tier2_tests --output /path/to/results
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any

from evals.test_suites.test_base import TestStatus
from evals.test_suites.tier2.test_integration import IntegrationTestSuite
from evals.test_suites.tier2.test_system import SystemTestSuite
from evals.test_suites.tier2.test_performance import PerformanceTestSuite


class Tier2TestOrchestrator:
    """Orchestrates all Tier 2 test suite execution."""
    
    def __init__(self, output_dir: Path = None):
        self.output_dir = output_dir or Path("evals/test_results")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.suites = []
        self.total_start_time = None
        self.total_end_time = None
    
    def run_all_suites(self) -> Dict[str, Any]:
        """Execute all Tier 2 test suites."""
        self.total_start_time = time.time()
        
        print("\n" + "="*70)
        print("TIER 2 TEST EXECUTION - Comprehensive Release Quality")
        print("="*70 + "\n")
        
        suites_to_run = [
            IntegrationTestSuite(),
            SystemTestSuite(),
            PerformanceTestSuite(),
        ]
        
        for suite in suites_to_run:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Starting {suite.suite_name}...")
            suite.run_all()
            suite.print_summary()
            
            # Save individual suite results
            suite_result_file = suite.save_results(self.output_dir)
            print(f"Suite results: {suite_result_file}\n")
            
            self.suites.append(suite)
        
        self.total_end_time = time.time()
        
        return self.generate_aggregate_report()
    
    def run_single_suite(self, suite_name: str) -> Dict[str, Any]:
        """Execute a single Tier 2 test suite."""
        self.total_start_time = time.time()
        
        suite_map = {
            "integration": IntegrationTestSuite(),
            "system": SystemTestSuite(),
            "performance": PerformanceTestSuite(),
        }
        
        if suite_name not in suite_map:
            raise ValueError(f"Unknown suite: {suite_name}. Available: {list(suite_map.keys())}")
        
        suite = suite_map[suite_name]
        
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Starting {suite.suite_name}...")
        suite.run_all()
        suite.print_summary()
        
        suite_result_file = suite.save_results(self.output_dir)
        print(f"Results saved to: {suite_result_file}")
        
        self.suites.append(suite)
        self.total_end_time = time.time()
        
        return self.generate_aggregate_report()
    
    def generate_aggregate_report(self) -> Dict[str, Any]:
        """Generate aggregate report across all suites."""
        total_ms = (self.total_end_time - self.total_start_time) * 1000 if self.total_start_time and self.total_end_time else 0
        
        aggregate = {
            "timestamp": datetime.now().isoformat(),
            "tier": 2,
            "execution_time_ms": total_ms,
            "suites": []
        }
        
        total_tests = 0
        total_passed = 0
        total_failed = 0
        total_skipped = 0
        total_errors = 0
        total_cost_usd = 0.0
        
        for suite in self.suites:
            suite_result = suite.get_suite_result()
            aggregate["suites"].append(suite_result.to_dict())
            
            total_tests += suite_result.total_tests
            total_passed += suite_result.passed
            total_failed += suite_result.failed
            total_skipped += suite_result.skipped
            total_errors += suite_result.errors
            total_cost_usd += suite_result.total_cost_usd
        
        aggregate["summary"] = {
            "total_tests": total_tests,
            "passed": total_passed,
            "failed": total_failed,
            "skipped": total_skipped,
            "errors": total_errors,
            "pass_rate": f"{(total_passed / total_tests * 100):.1f}%" if total_tests > 0 else "N/A",
        }
        
        aggregate["cost"] = {
            "total_usd": f"${total_cost_usd:.4f}",
            "note": "Tracks LLM API usage only (GPT-4 Turbo pricing)"
        }
        
        # Save aggregate report
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        aggregate_file = self.output_dir / f"TIER2_AGGREGATE_{timestamp}.json"
        with open(aggregate_file, 'w') as f:
            json.dump(aggregate, f, indent=2)
        
        # Print aggregate summary
        print("\n" + "="*70)
        print("TIER 2 AGGREGATE SUMMARY")
        print("="*70)
        print(f"Total Tests:   {total_tests}")
        print(f"  PASS:        {total_passed:>3} ({(total_passed/total_tests*100):.1f}%)" if total_tests > 0 else "  PASS:        0")
        print(f"  FAIL:        {total_failed:>3}")
        print(f"  SKIP:        {total_skipped:>3}")
        print(f"  ERROR:       {total_errors:>3}")
        print(f"Total Duration:{total_ms/1000:>3.1f}s")
        print(f"Total Cost:    ${total_cost_usd:.4f}")
        print(f"Release Ready: {'YES (all tests PASS)' if total_failed == 0 and total_errors == 0 else 'NO (fix failures/errors)'}")
        print("="*70 + "\n")
        print(f"Full report: {aggregate_file}\n")
        
        return aggregate


def main():
    parser = argparse.ArgumentParser(
        description="Run Tier 2 test suites for Merlion Express"
    )
    parser.add_argument(
        "--suite",
        choices=["all", "integration", "system", "performance"],
        default="all",
        help="Which test suite to run (default: all)"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("evals/test_results"),
        help="Output directory for results"
    )
    
    args = parser.parse_args()
    
    orchestrator = Tier2TestOrchestrator(output_dir=args.output)
    
    if args.suite == "all":
        report = orchestrator.run_all_suites()
    else:
        report = orchestrator.run_single_suite(args.suite)
    
    return report


if __name__ == "__main__":
    main()
