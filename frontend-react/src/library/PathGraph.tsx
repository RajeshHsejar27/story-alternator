import { Background, Controls, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { go, reader } from "./client";
import type { StoryNode } from "./client";

export default function PathGraph({
  book,
  paths,
  selected,
}: {
  book: string;
  paths: StoryNode[];
  selected: string;
}) {
  const depths = new Map<string, number>(),
    lanes = new Map<number, number>();
  // The API returns creation order. Parents are immutable and precede their children.
  const nodes = paths
    .filter((p) => !p.archived)
    .map((p) => {
      const depth = p.parent ? (depths.get(p.parent) ?? 0) + 1 : 0;
      const lane = lanes.get(depth) ?? 0;
      depths.set(p.id, depth);
      lanes.set(depth, lane + 1);
      return {
        id: p.id,
        data: { label: p.title },
        position: { x: lane * 230, y: depth * 110 },
        className: p.id === selected ? "current-path" : "",
      };
    });
  const edges = paths
    .filter((p) => p.parent && !p.archived)
    .map((p) => ({ id: p.id, source: p.parent!, target: p.id }));
  return (
    <div className="pathgraph">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        nodesConnectable={false}
        nodesDraggable={false}
        onlyRenderVisibleElements
        onNodeClick={(_, n) =>
          go(reader(book, n.id, paths.find((p) => p.id === n.id)?.saved))
        }
      >
        <Background />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
