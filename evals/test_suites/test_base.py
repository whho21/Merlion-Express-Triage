"""Base classes and utilities for modular test suites."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional, Any, Dict, List
from enum import Enum


class TestStatus(Enum):
    """Test outcome status."""
    PASS = "PASS"
    FAIL = "FAIL"
    SKIP = "SKIP"
    ERROR = "ERROR"


@dataclass
class TokenUsage:
    """Track LLM token usage and cost."""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    model: str = "gpt-4-turbo"
    cost_usd: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TestResult:
    """Result of a single test case."""
    test_id: str
    test_name: str
    category: str
    status: TestStatus
    duration_ms: float
    message: str = ""
    error: Optional[str] = None
    token_usage: Optional[TokenUsage] = None
    tags: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "test_id": self.test_id,
            "test_name": self.test_name,
            "category": self.category,
            "status": self.status.value,
            "duration_ms": self.duration_ms,
            "message": self.message,
            "error": self.error,
            "token_usage": self.token_usage.to_dict() if self.token_usage else None,
            "tags": self.tags
        }


@dataclass
class SuiteResult:
    """Result of a test suite execution."""
    suite_name: str
    suite_id: str
    tier: int  # 1 or 2
    timestamp: str
    total_tests: int
    passed: int
    failed: int
    skipped: int
    errors: int
    total_duration_ms: float
    total_token_usage: TokenUsage = field(default_factory=TokenUsage)
    total_cost_usd: float = 0.0
    test_results: List[TestResult] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "suite_name": self.suite_name,
            "suite_id": self.suite_id,
            "tier": self.tier,
            "timestamp": self.timestamp,
            "summary": {
                "total": self.total_tests,
                "passed": self.passed,
                "failed": self.failed,
                "skipped": self.skipped,
                "errors": self.errors,
            },
            "metrics": {
                "total_duration_ms": self.total_duration_ms,
                "total_token_usage": self.total_token_usage.to_dict(),
                "total_cost_usd": self.total_cost_usd,
            },
            "tests": [t.to_dict() for t in self.test_results]
        }


class TestSuiteBase:
    """Base class for modular test suites."""
    
    def __init__(self, suite_name: str, suite_id: str, tier: int):
        self.suite_name = suite_name
        self.suite_id = suite_id
        self.tier = tier
        self.results: List[TestResult] = []
        self.start_time = None
        self.end_time = None
        self.total_tokens = TokenUsage()
        
    def add_result(
        self,
        test_id: str,
        test_name: str,
        category: str,
        status: TestStatus,
        duration_ms: float,
        message: str = "",
        error: Optional[str] = None,
        token_usage: Optional[TokenUsage] = None,
        tags: Optional[List[str]] = None
    ) -> None:
        """Record a single test result."""
        result = TestResult(
            test_id=test_id,
            test_name=test_name,
            category=category,
            status=status,
            duration_ms=duration_ms,
            message=message,
            error=error,
            token_usage=token_usage,
            tags=tags or []
        )
        self.results.append(result)
        
        # Accumulate token usage
        if token_usage:
            self.total_tokens.input_tokens += token_usage.input_tokens
            self.total_tokens.output_tokens += token_usage.output_tokens
            self.total_tokens.cache_read_tokens += token_usage.cache_read_tokens
            self.total_tokens.cache_write_tokens += token_usage.cache_write_tokens
            self.total_tokens.cost_usd += token_usage.cost_usd
    
    def get_summary(self) -> Dict[str, int]:
        """Get pass/fail/skip/error counts."""
        summary = {
            "total": len(self.results),
            "passed": sum(1 for r in self.results if r.status == TestStatus.PASS),
            "failed": sum(1 for r in self.results if r.status == TestStatus.FAIL),
            "skipped": sum(1 for r in self.results if r.status == TestStatus.SKIP),
            "errors": sum(1 for r in self.results if r.status == TestStatus.ERROR),
        }
        return summary
    
    def get_suite_result(self) -> SuiteResult:
        """Generate final suite result."""
        summary = self.get_summary()
        total_ms = (self.end_time - self.start_time) * 1000 if self.start_time and self.end_time else 0
        
        return SuiteResult(
            suite_name=self.suite_name,
            suite_id=self.suite_id,
            tier=self.tier,
            timestamp=datetime.now().isoformat(),
            total_tests=summary["total"],
            passed=summary["passed"],
            failed=summary["failed"],
            skipped=summary["skipped"],
            errors=summary["errors"],
            total_duration_ms=total_ms,
            total_token_usage=self.total_tokens,
            total_cost_usd=self.total_tokens.cost_usd,
            test_results=self.results
        )
    
    def save_results(self, output_dir: Path) -> Path:
        """Save results to JSON file."""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = output_dir / f"{self.suite_id}_{timestamp}.json"
        
        suite_result = self.get_suite_result()
        with open(output_file, 'w') as f:
            json.dump(suite_result.to_dict(), f, indent=2)
        
        return output_file
    
    def print_summary(self) -> None:
        """Print human-readable test summary."""
        summary = self.get_summary()
        total_ms = (self.end_time - self.start_time) * 1000 if self.start_time and self.end_time else 0
        
        print(f"\n{'='*70}")
        print(f"TEST SUITE: {self.suite_name} (Tier {self.tier})")
        print(f"{'='*70}")
        print(f"Total Tests:  {summary['total']}")
        print(f"  PASS:       {summary['passed']:>3}")
        print(f"  FAIL:       {summary['failed']:>3}")
        print(f"  SKIP:       {summary['skipped']:>3}")
        print(f"  ERROR:      {summary['errors']:>3}")
        print(f"Duration:     {total_ms:.0f}ms")
        print(f"Token Usage:")
        print(f"  Input:      {self.total_tokens.input_tokens}")
        print(f"  Output:     {self.total_tokens.output_tokens}")
        print(f"  Cache Read: {self.total_tokens.cache_read_tokens}")
        print(f"  Cost:       ${self.total_tokens.cost_usd:.4f}")
        print(f"{'='*70}\n")
        
        # Print failures
        failures = [r for r in self.results if r.status == TestStatus.FAIL]
        if failures:
            print("FAILURES:")
            for result in failures:
                print(f"  {result.test_id}: {result.message}")
                if result.error:
                    print(f"    Error: {result.error[:100]}")
            print()
        
        # Print errors
        errors = [r for r in self.results if r.status == TestStatus.ERROR]
        if errors:
            print("ERRORS:")
            for result in errors:
                print(f"  {result.test_id}: {result.message}")
                if result.error:
                    print(f"    Error: {result.error[:100]}")
            print()


def calculate_llm_cost(
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    model: str = "gpt-4-turbo"
) -> float:
    """Calculate cost based on token usage and model pricing (as of 2026-11-23).
    
    GPT-4 Turbo pricing:
    - Input: $0.01 per 1K tokens
    - Output: $0.03 per 1K tokens
    - Cache read: $0.005 per 1K tokens (50% of input)
    - Cache write: $0.03 per 1K tokens (same as output)
    """
    if model == "gpt-4-turbo":
        cost = (input_tokens * 0.01 / 1000) + \
               (output_tokens * 0.03 / 1000) + \
               (cache_read_tokens * 0.005 / 1000) + \
               (cache_write_tokens * 0.03 / 1000)
        return cost
    elif model == "gpt-4-mini":
        # Approximate pricing (adjust as needed)
        cost = (input_tokens * 0.0005 / 1000) + \
               (output_tokens * 0.0015 / 1000)
        return cost
    else:
        # Default to turbo pricing
        return calculate_llm_cost(input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, "gpt-4-turbo")
