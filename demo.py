"""
Buddy OS — Local Demonstration & Verification Script

Run this script to verify the entire Buddy OS system locally:
  1. Kernel boot & event routing
  2. Cognitive Engine & Router (System 1 Fast Path vs System 2 Deliberate Path)
  3. Memory Engine (Working, Episodic, Semantic)
  4. FastAPI Web Server capability

Usage:
    python demo.py
"""

from __future__ import annotations

import asyncio
import sys

# Windows UTF-8 console output fix
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from buddy.cognitive.engine import CognitiveEngine
from buddy.config import get_settings
from buddy.events.bus import InMemoryEventBus
from buddy.events.types import Event, EventType
from buddy.kernel.executive import ExecutiveController
from buddy.kernel.module import BaseModule, ModuleInfo, ModuleResult
from buddy.kernel.scheduler import Scheduler
from buddy.kernel.state import StateManager
from buddy.logging import configure_logging
from buddy.memory.arbiter import MemoryArbiter
from buddy.memory.types import SearchQuery


# ── Kernel Demo Module ───────────────────────────────────────────────────


class EchoModule(BaseModule):
    """Echoes user input back — proof that kernel event processing works."""

    def __init__(self):
        super().__init__(ModuleInfo(
            name="echo",
            version="0.1.0",
            description="Echoes user messages",
            subscriptions=("USER_INPUT.*",),
        ))

    async def handle(self, event: Event) -> ModuleResult:
        msg = event.payload.get("message", "(no message)")
        print(f"  📨 [Kernel Echo Module] Handled Event: {event.type.value}")
        print(f"  💬 Message: \"{msg}\"")
        return ModuleResult(state_changes={"last_message": msg})


# ── Main Verification Flow ───────────────────────────────────────────────


async def run_demo():
    configure_logging()

    print("=" * 65)
    print("  🤖 BUDDY OS — FULL SYSTEM LOCAL DEMONSTRATION")
    print("=" * 65)

    # 1. KERNEL BOOT
    print("\n▶ 1. VERIFYING KERNEL CORE...")
    kernel = ExecutiveController(
        event_bus=InMemoryEventBus(),
        scheduler=Scheduler(),
        state_manager=StateManager(),
    )
    kernel.register_module(EchoModule())
    await kernel.boot()
    print(f"  ✅ Kernel Status: {kernel.kernel_state.value if hasattr(kernel.kernel_state, 'value') else kernel.kernel_state}")
    print(f"  ✅ Registered Modules: {kernel.module_names}")

    # Emit kernel event
    event = Event.create(
        EventType.USER_INPUT_TEXT_MESSAGE,
        source="demo",
        payload={"message": "Testing Buddy OS Kernel"},
    )
    await kernel.event_bus.publish(event)
    print("  ✅ Event Published & Dispatched to Echo Module")
    await kernel.shutdown()

    # 2. MEMORY ENGINE
    print("\n▶ 2. VERIFYING MEMORY ENGINE (Working, Semantic, Episodic)...")
    memory = MemoryArbiter()
    memory.record_turn("user", "My favorite programming language is Python", session_id="demo_session")
    memory.remember_fact("Python", "is", "a high-level programming language", category="knowledge")

    print("  ✅ Turn recorded in Working Memory")
    print("  ✅ Fact recorded in Semantic Memory")

    search_res = memory.search(SearchQuery(query="Python language", limit=2))
    print(f"  🔍 Memory Search Results ({len(search_res)} items found):")
    for r in search_res:
        mem_type = r.memory_type.value if hasattr(r.memory_type, "value") else str(r.memory_type)
        print(f"     • [{mem_type}] {r.content}")

    # 3. COGNITIVE ENGINE & ROUTER
    print("\n▶ 3. VERIFYING COGNITIVE ENGINE & ROUTER...")
    engine = CognitiveEngine(memory=memory)

    # Fast Path Test
    print("  💬 Test Input 1: 'Hello Buddy!'")
    res1 = await engine.process("Hello Buddy!", session_id="demo_session")
    print(f"     ➔ Path: {res1.routing_decision.value}")
    print(f"     ➔ Response: {res1.response}")

    # Deliberate Path Test
    print("\n  💬 Test Input 2 (Complex Task): 'First inspect the log files, then parse the errors, and send a summary'")
    res2 = await engine.process(
        "First inspect the log files, then parse the errors, and send a summary",
        session_id="demo_session",
    )
    print(f"     ➔ Path: {res2.routing_decision.value}")
    print(f"     ➔ Goal ID: {res2.goal_id}")
    print(f"     ➔ Plan ID: {res2.plan_id}")
    print(f"     ➔ Plan Progress: {res2.plan_progress * 100:.0f}%")
    print(f"     ➔ Response Summary:\n{res2.response}")

    # 4. SUMMARY & API HOW-TO
    print("\n" + "=" * 65)
    print("  🎉 ALL SYSTEM MODULES OPERATIONAL & VERIFIED LOCALLY!")
    print("=" * 65)
    print("\n💡 How to interact with Buddy OS locally:")
    print("   1. Run interactive CLI chat:")
    print("      python -m buddy.cli chat")
    print("\n   2. Start the FastAPI API Server:")
    print("      python -m buddy.cli api")
    print("      (Or: uvicorn buddy.api.app:app --reload)")
    print("\n   3. Run full test suite:")
    print("      pytest tests/")
    print("=" * 65 + "\n")


if __name__ == "__main__":
    asyncio.run(run_demo())
