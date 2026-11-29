const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const crypto = require("node:crypto");

const batchImport = require("../../frontend/batch_import.js");

function makeFakeFile(name, content) {
  const buf = Buffer.isBuffer(content) ? content : Buffer.from(String(content), "utf8");
  return {
    name,
    size: buf.length,
    _buffer: buf,
  };
}

async function fakeSha256(file) {
  return crypto.createHash("sha256").update(file._buffer).digest("hex");
}

test("HTML shell and CSS expose multi-file upload, design tokens, and responsive layout", () => {
  const html = fs.readFileSync("frontend/index.html", "utf8");
  const css = fs.readFileSync("frontend/styles.css", "utf8");
  const tokens = fs.readFileSync("frontend/tokens.css", "utf8");

  assert.match(html, /id="dataset-file-input"[^>]*multiple/);
  assert.match(html, /accept="\.csv,\.xlsx"/);
  assert.match(html, /id="upload-dropzone"[^>]*data-tour="import-upload"/);
  assert.match(html, /Adicione seus arquivos para importa/);
  assert.match(html, /id="import-queue-list"/);
  assert.match(html, /id="import-batch-summary"/);
  assert.match(html, /id="btn-clear-queue"/);
  assert.match(html, /id="btn-cancel-import"/);
  assert.match(html, /id="btn-retry-failed"/);
  assert.match(html, /\/static\/batch_import\.js/);

  assert.match(tokens, /--accent-primary:\s*#F2C230/);
  assert.match(tokens, /--font-display:\s*"Fustat"/);
  assert.match(tokens, /--font-body:\s*"Inter Tight"/);
  assert.match(tokens, /--font-mono:\s*"JetBrains Mono"/);

  assert.match(css, /\.upload-dropzone\.is-dragover/);
  assert.match(css, /\.import-queue-row/);
  assert.match(css, /@media \(max-width: 520px\)[\s\S]*\.import-batch-summary/);
});

test("progressive multi-file selection, removal, clearQueue, and individual validation", async () => {
  let existingDatasets = [
    {
      id: "ds_existing",
      filename: "ja_importado.csv",
      file_hash: crypto.createHash("sha256").update("conteudo-existente").digest("hex"),
      created_at: "2026-11-28T10:00:00Z",
    },
  ];

  const controller = batchImport.createBatchImportController({
    getExistingDatasets: () => existingDatasets,
    computeSha256: fakeSha256,
  });

  // 1. Primeira seleção múltipla (CSV válido + XLSX válido + .xls rejeitado + vazio rejeitado)
  await controller.addFiles([
    makeFakeFile("jan.csv", "periodo,receita\n2025-01,100\n"),
    makeFakeFile("fev.xlsx", "fake-xlsx-bytes-1"),
    makeFakeFile("antigo.xls", "legacy"),
    makeFakeFile("vazio.csv", ""),
  ]);

  let summary = controller.getSummary();
  assert.equal(summary.total, 4);
  assert.equal(summary.valid, 2);
  assert.equal(summary.invalid, 2);
  assert.equal(summary.waiting, 2);

  // 2. Adição progressiva preserva seleção anterior e detecta duplicidade por SHA-256 (não por nome)
  await controller.addFiles([
    makeFakeFile("jan.csv", "periodo,receita\n2025-01,200\n"), // mesmo nome, conteúdo diferente -> válido
    makeFakeFile("copia_jan.csv", "periodo,receita\n2025-01,100\n"), // conteúdo igual ao da fila -> rejeitado
    makeFakeFile("outro_nome.csv", "conteudo-existente"), // conteúdo igual ao do projeto -> rejeitado
  ]);

  summary = controller.getSummary();
  assert.equal(summary.total, 7);
  assert.equal(summary.valid, 3);
  assert.equal(summary.invalid, 4);

  const items = controller.getItems();
  const dupQueue = items.find((i) => i.name === "copia_jan.csv");
  const dupProj = items.find((i) => i.name === "outro_nome.csv");
  assert.equal(dupQueue.errorCode, "DUPLICATE_IN_QUEUE");
  assert.equal(dupProj.errorCode, "DUPLICATE_DATASET");

  // 3. Opt-in explícito para cópia duplicada
  assert.equal(controller.allowDuplicateItem(dupProj.id), true);
  assert.equal(controller.getSummary().waiting, 4);

  // 4. Remoção individual e limpeza da fila
  assert.equal(controller.removeItem(dupQueue.id), true);
  assert.equal(controller.getSummary().total, 6);
  assert.equal(controller.clearQueue(), true);
  assert.equal(controller.getSummary().total, 0);
});

test("partial failure isolation, bounded concurrency, selective retry, and dataset updates", async () => {
  const callsByName = new Map();
  const completedIds = [];
  let maxInFlight = 0;
  let inFlight = 0;
  let failSecondOnce = true;

  const controller = batchImport.createBatchImportController({
    computeSha256: fakeSha256,
    onFileCompleted: (item) => {
      if (item.dataset) completedIds.push(item.dataset.id);
    },
    uploadFileTransport: async ({ item, onProgress, onUploadComplete }) => {
      callsByName.set(item.name, (callsByName.get(item.name) || 0) + 1);
      inFlight += 1;
      maxInFlight = Math.max(maxInFlight, inFlight);
      onProgress(50);
      await new Promise((r) => setTimeout(r, 15));
      onUploadComplete();
      inFlight -= 1;

      if (item.name === "instavel.csv" && failSecondOnce) {
        failSecondOnce = false;
        const err = new Error("Serviço temporariamente sem RAM");
        err.status = 503;
        throw err;
      }

      return {
        dataset: {
          id: `ds_${item.name}`,
          filename: item.name,
          row_count: 10,
          column_count: 3,
          file_hash: item.sha256,
        },
        quality_report: { dataset_id: `ds_${item.name}` },
      };
    },
  });

  await controller.addFiles([
    makeFakeFile("a.csv", "a,1"),
    makeFakeFile("instavel.csv", "b,2"),
    makeFakeFile("c.xlsx", "c,3"),
    makeFakeFile("invalido.exe", "MZ"),
  ]);

  const firstRun = await controller.startImport({ projectId: "proj_1" });
  assert.equal(maxInFlight <= 2, true);
  assert.equal(firstRun.completed, 2);
  assert.equal(firstRun.failed, 1);
  assert.equal(firstRun.rejected, 1);
  assert.deepEqual(completedIds.sort(), ["ds_a.csv", "ds_c.xlsx"]);

  // Retry envia APENAS o arquivo com falha, sem reenviar os 2 já concluídos
  const retryRun = await controller.retryFailed({ projectId: "proj_1" });
  assert.equal(retryRun.completed, 3);
  assert.equal(retryRun.failed, 0);
  assert.equal(callsByName.get("a.csv"), 1);
  assert.equal(callsByName.get("c.xlsx"), 1);
  assert.equal(callsByName.get("instavel.csv"), 2);
});

test("cancellation aborts active transport and marks queued items cancelled while keeping completed files", async () => {
  const controller = batchImport.createBatchImportController({
    computeSha256: fakeSha256,
    uploadFileTransport: ({ item, registerAbort }) =>
      new Promise((resolve, reject) => {
        if (item.name === "rapido.csv") {
          resolve({ dataset: { id: "ds_rapido", filename: item.name, row_count: 2, column_count: 2 } });
          return;
        }
        const timer = setTimeout(() => {
          resolve({ dataset: { id: `ds_${item.name}`, filename: item.name, row_count: 2, column_count: 2 } });
        }, 200);
        registerAbort(() => {
          clearTimeout(timer);
          const err = new Error("Abortado");
          err.name = "AbortError";
          err.status = 499;
          reject(err);
        });
      }),
  });

  await controller.addFiles([
    makeFakeFile("rapido.csv", "col\n1\n"),
    makeFakeFile("lento1.csv", "col\n2\n"),
    makeFakeFile("lento2.csv", "col\n3\n"),
    makeFakeFile("lento3.csv", "col\n4\n"),
  ]);

  const runPromise = controller.startImport({ projectId: "proj_cancel" });
  await new Promise((r) => setTimeout(r, 20));
  assert.equal(controller.cancelImport(), true);
  const res = await runPromise;

  assert.equal(res.completed, 1);
  assert.equal(res.cancelled, 3);
});
