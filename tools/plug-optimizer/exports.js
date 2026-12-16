/* Local exporters. SVG/CSV retain engineering data; PDF embeds readable multilingual pages. */
window.PanelExports = (() => {
  const tr = (s) => (typeof PlugI18n === "undefined" ? s : PlugI18n.T(s));
  const language = () =>
    typeof PlugI18n === "undefined" ? "en" : PlugI18n.language();
  const esc = (s) =>
    String(s ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&apos;",
        })[c],
    );
  function download(name, data, type) {
    const url = URL.createObjectURL(
      data instanceof Blob ? data : new Blob([data], { type }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  }
  function usage(p, r) {
    return p.materials.map((m, mi) => {
      const src = r.sources.filter((s) => s.mi === mi),
        pieces = r.pieces.filter((x) => x.mi === mi);
      return {
        id: m.id,
        stock: m.stock,
        used: src.length,
        uncut: src.filter((s) => !s.cuts).length,
        cut: src.filter((s) => s.cuts).length,
        pieces: pieces.length,
        installed: pieces.reduce((n, x) => n + x.holes.length, 0),
        waste: src.reduce(
          (n, s) =>
            n +
            s.loss +
            s.free
              .filter(([a, b]) => b - a < m.minPiece)
              .reduce((n, [a, b]) => n + b - a, 0),
          0,
        ),
        reusable: src.reduce(
          (n, s) =>
            n +
            s.free
              .filter(([a, b]) => b - a >= m.minPiece)
              .reduce((n, [a, b]) => n + b - a, 0),
          0,
        ),
        remaining: m.stock - src.length,
      };
    });
  }
  function meta(p, r) {
    return {
      Project: p.name,
      Panel: `${p.panel.width} × ${p.panel.height} mm`,
      Diameter: p.panel.diameter,
      Holes: PanelEngineFactory().holes(p).length,
      Rule: p.rule,
      Pattern: JSON.stringify(p.pattern),
      Inventory: p.materials.map((m) => `${m.id}:${m.stock}`).join(" / "),
      Coverage: r?.validation
        ? `${r.validation.covered}/${r.validation.required}; ${tr("Open holes")} ${r.validation.open}; ${tr("Uncovered")} ${r.validation.missing.length}; ${tr("Incorrectly blocked")} ${r.validation.incorrect}`
        : tr("NOT SOLVED"),
      Usage: r
        ? usage(p, r)
            .map((m) => `${m.id} ${m.used}/${m.stock}`)
            .join(" / ")
        : tr("NOT SOLVED"),
      Cuts: r?.metrics?.cuts ?? "—",
      Status: r?.status || "NOT SOLVED",
      Readiness: r?.label || "NOT INSTALLATION READY · PROVISIONAL MODEL",
      Date: r?.date || new Date().toISOString(),
      Version: "1.1.0",
      Language: language(),
    };
  }
  function svg(p, r, body) {
    const m = meta(p, r),
      W = p.panel.width,
      H = p.panel.height,
      lines = [];
    for (const [k, v] of Object.entries(m)) {
      const value =
        tr(k) +
        ": " +
        (["Status", "Readiness", "Rule"].includes(k) ? tr(v) : v);
      for (let i = 0; i < value.length; i += 110)
        lines.push(value.slice(i, i + 110));
    }
    const footer = 95 + lines.length * 6,
      text = lines
        .map(
          (line, i) =>
            `<text x="-20" y="${H + 40 + i * 6}" font-family="sans-serif" font-size="3.3" fill="#233c38">${esc(line)}</text>`,
        )
        .join("");
    return `<svg xmlns="http://www.w3.org/2000/svg" xml:lang="${language()}" width="${W + 90}mm" height="${H + footer}mm" viewBox="-45 -42 ${W + 90} ${H + footer}"><metadata>${esc(JSON.stringify({ meta: m, geometry: p.panel, rects: p.rects, pattern: p.pattern, materials: p.materials, validation: r?.validation }))}</metadata><rect x="-45" y="-42" width="${W + 90}" height="${H + footer}" fill="white"/><text x="0" y="-29" font-family="sans-serif" font-size="7">${esc(tr("FINAL INSTALLATION LAYOUT"))}</text><text x="0" y="-24" font-family="sans-serif" font-size="3.6">${esc(p.name)}</text>${body}${text}</svg>`;
  }
  async function raster(svgText, type = "image/png", width = 2400) {
    const img = new Image(),
      url = URL.createObjectURL(new Blob([svgText], { type: "image/svg+xml" }));
    try {
      await new Promise((ok, no) => {
        img.onload = ok;
        img.onerror = no;
        img.src = url;
      });
      const c = document.createElement("canvas");
      c.width = width;
      c.height = Math.round((width * img.height) / img.width);
      const ctx = c.getContext("2d");
      ctx.fillStyle = "white";
      ctx.fillRect(0, 0, c.width, c.height);
      ctx.drawImage(img, 0, 0, c.width, c.height);
      return {
        blob: await new Promise((ok) => c.toBlob(ok, type, 0.92)),
        width: c.width,
        height: c.height,
      };
    } finally {
      URL.revokeObjectURL(url);
    }
  }
  function csv(p, r, hh) {
    const rows = Object.entries(meta(p, r)).map(([k, v]) => [
      "# " + tr(k),
      ["Status", "Readiness", "Rule"].includes(k) ? tr(v) : v,
    ]);
    rows.push(
      ["# " + tr("Pattern"), JSON.stringify(p.pattern)],
      [
        "Step",
        "Material",
        "Original Strip",
        "Piece",
        "Start Hole",
        "End Hole",
        "Direction",
        "Plugs",
        "Cuts",
        "Cut before piece",
        "Cut after piece",
        "Template Start (1-based)",
        "Template End",
        "X translation mm",
        "Y translation mm",
        "Covered Hole IDs",
      ].map(tr),
    );
    const sorted = [...r.pieces].sort(
      (a, b) => a.mi - b.mi || a.id.localeCompare(b.id),
    );
    sorted.forEach((x, i) =>
      rows.push([
        i + 1,
        x.material,
        x.source,
        x.id,
        hh[x.holes[0]]?.id,
        hh[x.holes.at(-1)]?.id,
        tr(p.materials[x.mi].direction),
        x.holes.length,
        x.cuts,
        !!x.cutBefore,
        !!x.cutAfter,
        x.a + 1,
        x.b,
        x.dx,
        x.dy,
        x.holes.map((k) => hh[k].id).join(";"),
      ]),
    );
    return (
      "\ufeff" +
      rows
        .map((row) =>
          row
            .map((x) => '"' + String(x ?? "").replace(/"/g, '""') + '"')
            .join(","),
        )
        .join("\r\n")
    );
  }
  // Canvas pages preserve Japanese/Chinese and user names without remote or unlicensed fonts.
  async function pdf(p, reports, bodies, comparison = false) {
    const images = [];
    const font = '"Segoe UI", "Yu Gothic", "Microsoft YaHei", sans-serif';
    async function addCanvas(canvas) {
      images.push({
        bytes: new Uint8Array(
          await (
            await new Promise((ok) => canvas.toBlob(ok, "image/jpeg", 0.93))
          ).arrayBuffer(),
        ),
        width: canvas.width,
        height: canvas.height,
      });
    }
    async function cover(svgText) {
      const r = await raster(svgText, "image/jpeg", 2000);
      images.push({
        bytes: new Uint8Array(await r.blob.arrayBuffer()),
        width: r.width,
        height: r.height,
        cover: true,
      });
    }
    async function ledger(title, lines) {
      let canvas,
        ctx,
        y,
        pageNumber = 0;
      function begin() {
        canvas = document.createElement("canvas");
        canvas.width = 1190;
        canvas.height = 1684;
        ctx = canvas.getContext("2d");
        ctx.fillStyle = "white";
        ctx.fillRect(0, 0, 1190, 1684);
        ctx.fillStyle = "#173e41";
        ctx.font = `bold 28px ${font}`;
        ctx.fillText(title, 60, 64);
        ctx.font = `16px ${font}`;
        ctx.fillStyle = "#344d52";
        ctx.fillText(p.name, 60, 95);
        ctx.fillText(
          tr("Page") +
            " " +
            ++pageNumber +
            " · " +
            tr("Fit to page, not 1:1; dimensions govern."),
          60,
          1642,
        );
        y = 135;
      }
      begin();
      for (const line of lines) {
        const rows = [];
        let part = "";
        for (const ch of String(line)) {
          if (ch === "\n" || ctx.measureText(part + ch).width > 1070) {
            rows.push(part);
            part = ch === "\n" ? "" : ch;
          } else part += ch;
        }
        if (part || !rows.length) rows.push(part);
        for (const row of rows) {
          if (y > 1588) {
            await addCanvas(canvas);
            begin();
          }
          ctx.fillText(row, 60, y);
          y += 25;
        }
      }
      await addCanvas(canvas);
    }
    for (let ri = 0; ri < reports.length; ri++) {
      const r = reports[ri],
        hh = PanelEngineFactory().holes(p),
        pieces = [...r.pieces].sort(
          (a, b) => a.mi - b.mi || a.id.localeCompare(b.id),
        ),
        m = meta(p, r);
      await cover(bodies[ri]);
      const lines = [];
      for (const [k, v] of Object.entries(m))
        lines.push(
          tr(k) +
            ": " +
            (["Status", "Readiness", "Rule"].includes(k) ? tr(v) : v),
        );
      lines.push("", tr("MATERIAL USAGE / 原条不重复计数"));
      for (const u of usage(p, r))
        lines.push(
          `${u.id} · ${tr("Stock")}: ${u.stock} · ${tr("Used")}: ${u.used} · ${tr("Uncut")}: ${u.uncut} · ${tr("Cut strips")}: ${u.cut} · ${tr("PLUGS")}: ${u.installed} · ${tr("Waste plugs")}: ${u.waste} · ${tr("Reusable plugs")}: ${u.reusable} · ${tr("Remaining")}: ${u.remaining}`,
        );
      lines.push(
        "",
        tr("CUTTING LEDGER"),
        tr("Cut indices refer to source-strip plugs; loss uses plug slots."),
      );
      for (const s of r.sources)
        lines.push(
          `${s.id} · ${tr("Total cuts")}: ${s.cuts} · ${tr("Loss")}: ${s.loss} · ${tr("Leftovers")}: ${s.free.map(([a, b]) => `${a + 1}–${b}`).join("; ") || tr("无")}`,
        );
      lines.push("", tr("INSTALLATION GUIDE"));
      pieces.forEach((x, i) => {
        lines.push(
          `${String(i + 1).padStart(3, "0")} · ${x.material} · ${x.source} / ${x.id} · ${hh[x.holes[0]].id} → ${hh[x.holes.at(-1)].id}`,
        );
        lines.push(
          `   ${tr(p.materials[x.mi].direction)} · ${tr("PLUGS")}: ${x.holes.length} · ${tr("Cuts")}: ${x.cuts} · ${tr("Keep")}: ${x.a + 1}–${x.b} · XY (${x.dx.toFixed(3)}, ${x.dy.toFixed(3)}) mm`,
        );
      });
      await ledger(
        tr("INSTALLATION GUIDE") +
          " / " +
          tr(r.mode === "cutting" ? "Minimum Cutting" : "Minimum Material"),
        lines,
      );
    }
    if (comparison) {
      const lines = [];
      for (const r of reports) {
        lines.push(
          tr(r.mode === "cutting" ? "Minimum Cutting" : "Minimum Material"),
          tr(r.status),
          tr(r.label),
        );
        for (const [label, key] of [
          ["Consumed strips", "strips"],
          ["Total cuts", "cuts"],
          ["Cut strips", "cutStrips"],
          ["Waste plugs", "waste"],
          ["Reusable plugs", "leftover"],
          ["Installation steps", "steps"],
        ])
          lines.push(tr(label) + ": " + r.metrics[key]);
        lines.push(tr("Elapsed") + ": " + r.elapsed.toFixed(3) + " s");
        for (const u of usage(p, r))
          lines.push(u.id + " · " + tr("Remaining") + ": " + u.remaining);
        lines.push("");
      }
      await ledger(tr("SOLUTION COMPARISON REPORT"), lines);
    }
    const enc = new TextEncoder(),
      objs = [null],
      add = (data) => {
        objs.push(typeof data === "string" ? enc.encode(data) : data);
        return objs.length - 1;
      },
      join = (arrays) => {
        const out = new Uint8Array(arrays.reduce((n, a) => n + a.length, 0));
        let pos = 0;
        for (const a of arrays) {
          out.set(a, pos);
          pos += a.length;
        }
        return out;
      };
    const pages = add(""),
      pageIds = [];
    for (const item of images) {
      const image = add(
        join([
          enc.encode(
            `<< /Type /XObject /Subtype /Image /Width ${item.width} /Height ${item.height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${item.bytes.length} >>\nstream\n`,
          ),
          item.bytes,
          enc.encode("\nendstream"),
        ]),
      );
      const maxW = 575.28,
        maxH = 821.89,
        scale = Math.min(maxW / item.width, maxH / item.height),
        w = item.width * scale,
        h = item.height * scale,
        stream = `q ${w} 0 0 ${h} ${(595.28 - w) / 2} ${(841.89 - h) / 2} cm /Im Do Q\n`,
        content = add(
          `<< /Length ${enc.encode(stream).length} >>\nstream\n${stream}endstream`,
        );
      pageIds.push(
        add(
          `<< /Type /Page /Parent ${pages} 0 R /MediaBox [0 0 595.28 841.89] /Resources << /XObject << /Im ${image} 0 R >> >> /Contents ${content} 0 R >>`,
        ),
      );
    }
    objs[pages] = enc.encode(
      `<< /Type /Pages /Kids [${pageIds.map((i) => i + " 0 R").join(" ")}] /Count ${pageIds.length} >>`,
    );
    const root = add(`<< /Type /Catalog /Pages ${pages} 0 R >>`),
      chunks = [enc.encode("%PDF-1.4\n")],
      offsets = [0];
    let len = chunks[0].length;
    for (let i = 1; i < objs.length; i++) {
      offsets.push(len);
      const chunk = join([
        enc.encode(`${i} 0 obj\n`),
        objs[i],
        enc.encode("\nendobj\n"),
      ]);
      chunks.push(chunk);
      len += chunk.length;
    }
    chunks.push(
      enc.encode(
        `xref\n0 ${objs.length}\n0000000000 65535 f \n` +
          offsets
            .slice(1)
            .map((x) => String(x).padStart(10, "0") + " 00000 n \n")
            .join("") +
          `trailer\n<< /Size ${objs.length} /Root ${root} 0 R >>\nstartxref\n${len}\n%%EOF`,
      ),
    );
    return new Blob(chunks, { type: "application/pdf" });
  }
  return { esc, download, meta, svg, raster, csv, pdf, usage };
})();
