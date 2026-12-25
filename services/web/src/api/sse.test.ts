import { expect, test } from "vitest";
import { readEvents } from "./sse";

async function read(chunks: Uint8Array[]): Promise<unknown[]> {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(chunk);
      controller.close();
    },
  });
  const events: unknown[] = [];
  for await (const event of readEvents(body)) events.push(event);
  return events;
}

test("events survive any split of the stream, even inside a letter", async () => {
  const source = 'event: a\ndata: {"text":"Привет\u2028мир"}\n\n';
  const bytes = new TextEncoder().encode(`${source}: ping\n\n${source}`);
  const event = { text: "Привет\u2028мир" };

  const single = Array.from(bytes, (byte) => Uint8Array.of(byte));

  expect(await read([bytes])).toEqual([event, event]);
  expect(await read(single)).toEqual([event, event]);
});
