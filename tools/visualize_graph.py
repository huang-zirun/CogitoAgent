"""
Visualization tool for the LangGraph workflow
Generates a visual diagram of the master graph structure
"""
import sys
from pathlib import Path

# Keep console output readable on Windows shells that still default to GBK.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Add repository root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from agents.master_graph import master_graph

    print("=" * 60)
    print("Cogito Agent System - Graph Visualization")
    print("=" * 60)

    # Get the graph structure
    print("\nMaster Graph Structure:")
    print("-" * 60)

    # Try to generate Mermaid diagram
    try:
        mermaid = master_graph.get_graph().draw_mermaid()
        print("\nMermaid Diagram:")
        print(mermaid)

        # Save to file
        output_file = "workflow_diagram.mmd"
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(mermaid)
        print(f"\n✅ Saved diagram to: {output_file}")
        print("   View online at: https://mermaid.live/")

    except Exception as e:
        print(f"⚠️  Could not generate Mermaid diagram: {e}")

    # Display node information
    print("\n" + "=" * 60)
    print("Graph Nodes:")
    print("=" * 60)

    nodes_info = {
        "initialize": (
            "Read manuscripts.txt and create project structure "
            "(date dir, manuscripts.json, empty .docx)"
        ),
        "process_paper": (
            "Wrapper node — receives one PaperState per Send invocation and "
            "runs the full paper_graph pipeline: "
            "download → convert → ocr → review → save"
        ),
        "aggregate": (
            "Fan-in collector — counts completed / failed papers using the "
            "in-memory paper_results list accumulated by operator.add"
        ),
        "export": (
            "Read manuscripts.json and render the final Word document (.docx)"
        ),
    }

    for node, desc in nodes_info.items():
        print(f"\n  {node}:")
        # Wrap long descriptions at 70 chars
        words = desc.split()
        line = "    └─ "
        for word in words:
            if len(line) + len(word) + 1 > 78:
                print(line)
                line = "       " + word + " "
            else:
                line += word + " "
        if line.strip():
            print(line)

    print("\n" + "=" * 60)
    print("Workflow Flow (LangGraph Map-Reduce):")
    print("=" * 60)
    print("""
START
  ↓
initialize
  │  (conditional edge — dispatch_papers routing function)
  │  returns [Send("process_paper", <PaperState>), ...] × N
  ↓
process_paper   ← runs in parallel for every manuscript
  ├─ Paper 1: download → convert → ocr → review → save
  ├─ Paper 2: download → convert → ocr → review → save
  └─ Paper N: download → convert → ocr → review → save
  │  (operator.add reducer accumulates results into paper_results)
  ↓
aggregate
  │  (conditional edge — route_after_aggregate)
  ↓
export  →  generates YYMMDD.docx
  ↓
END
    """)

    # Print node list from the compiled graph
    try:
        actual_nodes = list(master_graph.get_graph().nodes.keys())
        print("Compiled graph nodes:")
        for n in actual_nodes:
            print(f"  • {n}")
    except Exception as e:
        print(f"⚠️  Could not read compiled node list: {e}")

    print("=" * 60)

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
