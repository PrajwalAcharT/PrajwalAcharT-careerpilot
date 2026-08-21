"""Render the REAL LangGraph graph to an image.

Run:  python make_diagram.py

This asks LangGraph itself to draw the graph it built in agent.py, so the picture is
always in sync with the actual nodes and edges. It writes:
  - diagram.png       (an image — needs internet, uses the free mermaid.ink renderer)
  - graph_auto.mmd    (the Mermaid text — always works, paste into https://mermaid.live)
"""
from agent import build_graph

graph = build_graph().get_graph()

# Always save the Mermaid text (works offline, renders anywhere).
with open("graph_auto.mmd", "w", encoding="utf-8") as f:
    f.write(graph.draw_mermaid())
print("Wrote graph_auto.mmd")

# Try to save a PNG image (needs internet).
try:
    with open("diagram.png", "wb") as f:
        f.write(graph.draw_mermaid_png())
    print("Wrote diagram.png  ")
except Exception as e:
    print("Could not render diagram.png (needs internet):", e)
    print("Open graph_auto.mmd or diagram.mmd at https://mermaid.live instead.")
