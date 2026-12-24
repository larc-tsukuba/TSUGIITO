// The release bundle and the workbook are both ordinary, single-disk ZIPs.
// Keep processing local. The worker uses the browser's native DEFLATE codec.
const encoder = new TextEncoder();
const crcTable = Uint32Array.from({length: 256}, (_, n) => {
    for (let i = 0; i < 8; i++) n = (n >>> 1) ^ (n & 1 ? 0xedb88320 : 0);
    return n;
});
function crc32(bytes, crc = -1) {
    for (const n of bytes) crc = crcTable[(crc ^ n) & 255] ^ (crc >>> 8);
    return crc;
}

// Read one entry by its exact path, without expanding unrelated files.
export async function readEntry(buffer, name) {
    const v = new DataView(buffer);
    const u16 = i => v.getUint16(i, true), u32 = i => v.getUint32(i, true);
    const end = buffer.byteLength - 22; // our archives have no ZIP comment
    if (end < 0 || u32(end) !== 0x06054b50) throw Error("Incomplete archive");
    const decoder = new TextDecoder("utf-8", {fatal: true});
    for (let p = u32(end + 16); p < end;) {
        if (u32(p) !== 0x02014b50) throw Error("Invalid directory");
        const len = u16(p + 28);
        if (decoder.decode(new Uint8Array(buffer, p + 46, len)) === name) {
            const local = u32(p + 42);
            if (u32(local) !== 0x04034b50 || u16(p + 10) !== 8) throw Error("Unsupported entry");
            const start = local + 30 + u16(local + 26) + u16(local + 28);
            const body = new Blob([new Uint8Array(buffer, start, u32(p + 20))]).stream();
            const stream = body.pipeThrough(new DecompressionStream("deflate-raw"));
            const bytes = new Uint8Array(await new Response(stream).arrayBuffer());
            if (bytes.length !== u32(p + 24) || (~crc32(bytes) >>> 0) !== u32(p + 16)) throw Error("Damaged entry");
            return decoder.decode(bytes);
        }
        p += 46 + len + u16(p + 30) + u16(p + 32);
    }
    throw Error("Missing " + name);
}

async function workbookZip(files) {
    const parts = [], directory = [];
    let offset = 0, directorySize = 0;
    for (const [path, chunks] of files) {
        let crc = -1, size = 0;
        // Compress a sheet incrementally so we never hold all its XML in memory.
        const input = new ReadableStream({
            pull(controller) {
                const {value, done} = chunks.next();
                if (done) return controller.close();
                const bytes = encoder.encode(value);
                crc = crc32(bytes, crc);
                size += bytes.length;
                controller.enqueue(bytes);
            }
        });
        const data = await new Response(input.pipeThrough(new CompressionStream("deflate-raw"))).blob();
        const name = encoder.encode(path);
        const header = new DataView(new ArrayBuffer(30));
        header.setUint32(0, 0x04034b50, true);
        header.setUint16(4, 20, true);
        header.setUint16(8, 8, true);
        header.setUint16(12, 33, true); // 1980-01-01
        header.setUint32(14, ~crc, true);
        header.setUint32(18, data.size, true);
        header.setUint32(22, size, true);
        header.setUint16(26, name.length, true);
        const central = new DataView(new ArrayBuffer(46));
        central.setUint32(0, 0x02014b50, true);
        central.setUint16(4, 20, true);
        new Uint8Array(central.buffer).set(new Uint8Array(header.buffer, 4), 6);
        central.setUint32(42, offset, true);
        parts.push(header, name, data);
        directory.push(central, name);
        directorySize += 46 + name.length;
        offset += 30 + name.length + data.size;
    }
    const end = new DataView(new ArrayBuffer(22));
    end.setUint32(0, 0x06054b50, true);
    end.setUint16(8, files.length, true);
    end.setUint16(10, files.length, true);
    end.setUint32(12, directorySize, true);
    end.setUint32(16, offset, true);
    return new Blob([...parts, ...directory, end], {type:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"});
}

const main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const types = "application/vnd.openxmlformats-officedocument.spreadsheetml.";
const relationships = links => '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
    links.map(([kind, path], i) => '<Relationship Id="rId' + (i+1) + '" Type="' + rel + '/' + kind +
        '" Target="' + path + '"/>').join("") + '</Relationships>';
const styles = '<styleSheet xmlns="' + main + '">' +
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>' +
    '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>' +
    '<fill><patternFill patternType="solid"><fgColor rgb="FF282535"/><bgColor indexed="64"/></patternFill></fill></fills>' +
    '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>' +
    '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>' +
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFill="1" applyFont="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf></cellXfs>' +
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';

const escape = s => s.replace(/_x[\da-f]{4}_/gi, m => "_x005F_" + m.slice(1))
    .replace(/[\x00-\x08\x0B\x0C\x0E-\x1F\uFFFE\uFFFF]/g, " ")
    .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
function column(i) {
    return (i >= 26 ? column(Math.floor(i / 26) - 1) : "") + String.fromCharCode(65 + i % 26);
}
function* worksheet({columns, rows, height = 42, freeze = 2}) {
    const names = columns.map((_, i) => column(i));
    yield '<worksheet xmlns="' + main + '"><sheetViews><sheetView workbookViewId="0">' +
        '<pane xSplit="' + freeze + '" ySplit="1" topLeftCell="' + column(freeze) + '2" activePane="bottomRight" state="frozen"/></sheetView></sheetViews><cols>' +
        columns.map(([, width], i) => '<col min="' + (i+1) + '" max="' + (i+1) + '" width="' + width + '" customWidth="1"/>').join("") +
        '</cols><sheetData>';
    let n = 0, chunk = "";
    function row(values) {
        n++;
        if (n > 1048576 || values.length !== columns.length) throw Error("Invalid worksheet size");
        chunk += '<row r="' + n + '" ht="' + (n === 1 ? 34 : height) + '" customHeight="1">';
        values.forEach((value, i) => {
            if (value == null || value === "") return;
            if (value.length > 32767) throw Error("Cell too long");
            const start = '<c r="' + names[i] + n + '"';
            chunk += typeof value === "number" ? start + '><v>' + value + '</v></c>' :
                start + (n === 1 ? ' s="1"' : '') + ' t="inlineStr"><is><t xml:space="preserve">' + escape(value) + '</t></is></c>';
        });
        chunk += '</row>';
    }
    row(columns.map(([title]) => title));
    for (const values of rows) {
        row(values);
        if (chunk.length > 65536) { yield chunk; chunk = ""; }
    }
    yield chunk + '</sheetData><autoFilter ref="A1:' + names.at(-1) + n + '"/></worksheet>';
}

export function workbook(sheets) {
    const sheetLinks = sheets.map((_, i) => ["worksheet", "worksheets/sheet" + (i+1) + ".xml"]);
    const links = [...sheetLinks, ["styles", "styles.xml"]];
    const book = '<workbook xmlns="' + main + '" xmlns:r="' + rel + '"><sheets>' +
        sheets.map(({name}, i) => '<sheet name="' + escape(name) + '" sheetId="' + (i+1) + '" r:id="rId' + (i+1) + '"/>').join("") +
        '</sheets></workbook>';
    const content = '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' +
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
        '<Default Extension="xml" ContentType="application/xml"/>' +
        [...links, ["sheet.main", "workbook.xml"]].map(([kind, path]) =>
            '<Override PartName="/xl/' + path + '" ContentType="' + types + kind + '+xml"/>').join("") + '</Types>';
    const file = (path, xml) => [path, [xml].values()];
    return workbookZip([
        file("[Content_Types].xml", content),
        file("_rels/.rels", relationships([["officeDocument", "xl/workbook.xml"]])),
        file("xl/workbook.xml", book),
        file("xl/_rels/workbook.xml.rels", relationships(links)),
        file("xl/styles.xml", styles),
        ...sheets.map((sheet, i) => ["xl/" + sheetLinks[i][1], worksheet(sheet)])
    ]);
}
