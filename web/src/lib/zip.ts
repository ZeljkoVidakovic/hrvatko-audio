import { crc32 } from "node:zlib";
import { createReadStream, readFileSync, statSync } from "node:fs";
import { basename } from "node:path";

function dosDateTime(date = new Date()): { time: number; date: number } {
  const time =
    ((date.getHours() & 0x1f) << 11) | ((date.getMinutes() & 0x3f) << 5) | (Math.floor(date.getSeconds() / 2) & 0x1f);
  const dosDate =
    (((date.getFullYear() - 1980) & 0x7f) << 9) | (((date.getMonth() + 1) & 0xf) << 5) | (date.getDate() & 0x1f);
  return { time, date: dosDate };
}

function uniqueName(name: string, used: Set<string>): string {
  const cleaned = basename(name).replace(/[\\/]/g, "_") || "download";
  if (!used.has(cleaned)) {
    used.add(cleaned);
    return cleaned;
  }
  const dot = cleaned.lastIndexOf(".");
  const stem = dot > 0 ? cleaned.slice(0, dot) : cleaned;
  const ext = dot > 0 ? cleaned.slice(dot) : "";
  let index = 2;
  let candidate = `${stem} (${index})${ext}`;
  while (used.has(candidate)) {
    index += 1;
    candidate = `${stem} (${index})${ext}`;
  }
  used.add(candidate);
  return candidate;
}

type ZipEntry = {
  path: string;
  nameBuf: Buffer;
  size: number;
};

function prepareEntries(files: Array<{ path: string; name?: string }>): ZipEntry[] {
  const used = new Set<string>();
  return files.map((file) => {
    const name = uniqueName(file.name || file.path, used);
    return {
      path: file.path,
      nameBuf: Buffer.from(name, "utf8"),
      size: statSync(file.path).size,
    };
  });
}

function localHeader(entry: ZipEntry, stamp: { time: number; date: number }, crc: number, size: number): Buffer {
  const local = Buffer.alloc(30);
  local.writeUInt32LE(0x04034b50, 0);
  local.writeUInt16LE(20, 4);
  local.writeUInt16LE(0x0800, 6);
  local.writeUInt16LE(0, 8);
  local.writeUInt16LE(stamp.time, 10);
  local.writeUInt16LE(stamp.date, 12);
  local.writeUInt32LE(crc >>> 0, 14);
  local.writeUInt32LE(size, 18);
  local.writeUInt32LE(size, 22);
  local.writeUInt16LE(entry.nameBuf.length, 26);
  local.writeUInt16LE(0, 28);
  return Buffer.concat([local, entry.nameBuf]);
}

function centralHeader(
  entry: ZipEntry,
  stamp: { time: number; date: number },
  crc: number,
  size: number,
  offset: number,
): Buffer {
  const central = Buffer.alloc(46);
  central.writeUInt32LE(0x02014b50, 0);
  central.writeUInt16LE(20, 4);
  central.writeUInt16LE(20, 6);
  central.writeUInt16LE(0x0800, 8);
  central.writeUInt16LE(0, 10);
  central.writeUInt16LE(stamp.time, 12);
  central.writeUInt16LE(stamp.date, 14);
  central.writeUInt32LE(crc >>> 0, 16);
  central.writeUInt32LE(size, 20);
  central.writeUInt32LE(size, 24);
  central.writeUInt16LE(entry.nameBuf.length, 28);
  central.writeUInt16LE(0, 30);
  central.writeUInt16LE(0, 32);
  central.writeUInt16LE(0, 34);
  central.writeUInt16LE(0, 36);
  central.writeUInt32LE(0, 38);
  central.writeUInt32LE(offset, 42);
  return Buffer.concat([central, entry.nameBuf]);
}

function endRecord(count: number, centralSize: number, offset: number): Buffer {
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(0, 4);
  end.writeUInt16LE(0, 6);
  end.writeUInt16LE(count, 8);
  end.writeUInt16LE(count, 10);
  end.writeUInt32LE(centralSize, 12);
  end.writeUInt32LE(offset, 16);
  end.writeUInt16LE(0, 20);
  return end;
}

async function crcAndSize(path: string): Promise<{ crc: number; size: number }> {
  let crc = 0;
  let size = 0;
  const stream = createReadStream(path);
  for await (const chunk of stream) {
    const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
    crc = crc32(buf, crc);
    size += buf.length;
  }
  return { crc: crc >>> 0, size };
}

export function zipContentLength(files: Array<{ path: string; name?: string }>): number {
  const entries = prepareEntries(files);
  let total = 22;
  for (const entry of entries) {
    total += 30 + entry.nameBuf.length + entry.size;
    total += 46 + entry.nameBuf.length;
  }
  return total;
}

export async function* iterateZip(files: Array<{ path: string; name?: string }>): AsyncGenerator<Buffer> {
  const entries = prepareEntries(files);
  const stamp = dosDateTime();
  const centrals: Buffer[] = [];
  let offset = 0;
  for (const entry of entries) {
    const hashed = await crcAndSize(entry.path);
    const header = localHeader(entry, stamp, hashed.crc, hashed.size);
    const localOffset = offset;
    yield header;
    offset += header.length;
    const stream = createReadStream(entry.path);
    for await (const chunk of stream) {
      const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
      yield buf;
      offset += buf.length;
    }
    centrals.push(centralHeader(entry, stamp, hashed.crc, hashed.size, localOffset));
  }
  const centralDir = Buffer.concat(centrals);
  yield centralDir;
  yield endRecord(entries.length, centralDir.length, offset);
}

export function zipReadableStream(
  files: Array<{ path: string; name?: string }>,
  request?: Request,
): ReadableStream<Uint8Array> {
  const iterator = iterateZip(files);
  let cancelled = false;
  const abort = () => {
    cancelled = true;
    void iterator.return?.(undefined);
  };
  request?.signal.addEventListener("abort", abort, { once: true });
  return new ReadableStream<Uint8Array>({
    async pull(controller) {
      if (cancelled || request?.signal.aborted) {
        controller.close();
        return;
      }
      const { value, done } = await iterator.next();
      if (done) {
        request?.signal.removeEventListener("abort", abort);
        controller.close();
        return;
      }
      controller.enqueue(value);
    },
    cancel() {
      abort();
    },
  });
}

export function buildZip(files: Array<{ path: string; name?: string }>): Buffer {
  const locals: Buffer[] = [];
  const centrals: Buffer[] = [];
  const entries = prepareEntries(files);
  const stamp = dosDateTime();
  let offset = 0;
  for (const entry of entries) {
    const data = readFileSync(entry.path);
    const crc = crc32(data) >>> 0;
    const header = localHeader(entry, stamp, crc, data.length);
    locals.push(header, data);
    centrals.push(centralHeader(entry, stamp, crc, data.length, offset));
    offset += header.length + data.length;
  }
  const centralDir = Buffer.concat(centrals);
  return Buffer.concat([...locals, centralDir, endRecord(entries.length, centralDir.length, offset)]);
}
