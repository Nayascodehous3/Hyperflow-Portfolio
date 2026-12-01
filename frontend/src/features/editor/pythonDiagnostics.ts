import { parser } from "@lezer/python";

export interface PythonSyntaxIssue {
  line: number;
  column: number;
}

/** Parse Python locally so the editor can show immediate syntax feedback. */
export function findPythonSyntaxIssues(source: string): PythonSyntaxIssue[] {
  if (!source.trim()) return [];

  const lineStarts = [0];
  for (let index = 0; index < source.length; index += 1) {
    if (source[index] === "\n") lineStarts.push(index + 1);
  }

  const issues = new Map<number, PythonSyntaxIssue>();
  parser.parse(source).iterate({
    enter(node) {
      if (!node.type.isError) return;
      let low = 0;
      let high = lineStarts.length;
      while (low < high) {
        const middle = (low + high) >>> 1;
        if (lineStarts[middle] <= node.from) low = middle + 1;
        else high = middle;
      }
      const lineIndex = Math.max(0, low - 1);
      issues.set(lineIndex + 1, {
        line: lineIndex + 1,
        column: node.from - lineStarts[lineIndex] + 1,
      });
    },
  });
  return [...issues.values()];
}
