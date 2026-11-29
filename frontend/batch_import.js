/**
 * EcoBI Intelligence — Controlador de Importação em Lote (Multi-File Upload)
 *
 * Responsável por:
 * - Máquina de estados por arquivo (Aguardando, Validando, Na fila, Enviando,
 *   Processando, Concluído, Rejeitado, Falhou, Cancelado).
 * - Adição progressiva de arquivos via seletor múltiplo ou drag-and-drop.
 * - Validação individual (extensão, tamanho, arquivo vazio, limite do lote, SHA-256).
 * - Controle de concorrência limitada (padrão 2 uploads simultâneos).
 * - Cancelamento real via XMLHttpRequest.abort() e nova tentativa seletiva.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.EcoBIBatchImport = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const STATES = Object.freeze({
    WAITING: "waiting",
    VALIDATING: "validating",
    QUEUED: "queued",
    UPLOADING: "uploading",
    PROCESSING: "processing",
    COMPLETED: "completed",
    REJECTED: "rejected",
    FAILED: "failed",
    CANCELLED: "cancelled",
  });

  const STATE_META = Object.freeze({
    waiting: { label: "Aguardando", badgeClass: "badge-neutral" },
    validating: { label: "Validando", badgeClass: "badge-info" },
    queued: { label: "Na fila", badgeClass: "badge-info" },
    uploading: { label: "Enviando", badgeClass: "badge-warning" },
    processing: { label: "Processando", badgeClass: "badge-warning" },
    completed: { label: "Concluído", badgeClass: "badge-approved" },
    rejected: { label: "Rejeitado", badgeClass: "badge-rejected" },
    failed: { label: "Falhou", badgeClass: "badge-rejected" },
    cancelled: { label: "Cancelado", badgeClass: "badge-neutral" },
  });

  const DEFAULT_POLICY = Object.freeze({
    allowedExtensions: [".csv", ".xlsx"],
    maxFileSizeMb: 50,
    maxFileSizeBytes: 50 * 1024 * 1024,
    maxBatchFiles: 20,
    maxConcurrency: 2,
    supportsCancellation: true,
  });

  function getFileExtension(filename) {
    const name = String(filename || "").trim();
    const dotIdx = name.lastIndexOf(".");
    if (dotIdx <= 0) return "";
    return name.slice(dotIdx).toLowerCase();
  }

  function getFileKind(filename) {
    const ext = getFileExtension(filename);
    if (ext === ".csv") return "CSV";
    if (ext === ".xlsx") return "XLSX";
    if (ext === ".xls") return "XLS";
    return ext ? ext.slice(1).toUpperCase() : "ARQ";
  }

  function formatBytes(bytes) {
    const num = Number(bytes || 0);
    if (!Number.isFinite(num) || num <= 0) return "0 B";
    if (num < 1024) return `${num} B`;
    if (num < 1024 * 1024) return `${(num / 1024).toFixed(1).replace(".", ",")} KB`;
    return `${(num / (1024 * 1024)).toFixed(2).replace(".", ",")} MB`;
  }

  async function defaultComputeFileSha256(file) {
    if (!file) return "";
    if (typeof crypto !== "undefined" && crypto.subtle && typeof file.arrayBuffer === "function") {
      const buffer = await file.arrayBuffer();
      const digest = await crypto.subtle.digest("SHA-256", buffer);
      const bytes = Array.from(new Uint8Array(digest));
      return bytes.map((b) => b.toString(16).padStart(2, "0")).join("");
    }
    return "";
  }

  function createHttpError(status, payload, fallbackDetail) {
    const detail =
      (payload && (payload.detail || payload.message || payload.error)) ||
      fallbackDetail ||
      `Erro HTTP ${status}`;
    const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
    err.status = status;
    err.payload = payload || {};
    err.errorCode = (payload && payload.error_code) || "";
    err.guidance = (payload && payload.guidance) || "";
    err.existingDataset = (payload && payload.existing_dataset) || null;
    return err;
  }

  function uploadFileWithXhr({
    projectId,
    item,
    batchId,
    getAuthToken,
    refreshSession,
    onProgress,
    onUploadComplete,
    registerAbort,
    _retriedAuth = false,
  }) {
    return new Promise((resolve, reject) => {
      if (typeof XMLHttpRequest === "undefined") {
        reject(new Error("XMLHttpRequest indisponível neste ambiente."));
        return;
      }

      const params = new URLSearchParams();
      if (batchId) params.set("batch_id", batchId);
      if (item.id) params.set("import_id", item.id);
      if (item.allowDuplicate) params.set("duplicate_policy", "allow");

      const url = `/api/projects/${encodeURIComponent(projectId)}/datasets/upload?${params.toString()}`;
      const xhr = new XMLHttpRequest();
      let settled = false;

      if (typeof registerAbort === "function") {
        registerAbort(() => {
          if (!settled) {
            try {
              xhr.abort();
            } catch (_) {
              // ignore abort error
            }
          }
        });
      }

      xhr.open("POST", url, true);
      const token = typeof getAuthToken === "function" ? getAuthToken() : "";
      if (token) {
        xhr.setRequestHeader("Authorization", `Bearer ${token}`);
        xhr.setRequestHeader("X-Session-Token", token);
      }

      xhr.upload.onprogress = (evt) => {
        if (evt.lengthComputable && evt.total > 0 && typeof onProgress === "function") {
          const pct = Math.round((evt.loaded / evt.total) * 100);
          onProgress(pct);
        }
      };

      xhr.upload.onload = () => {
        if (typeof onUploadComplete === "function") {
          onUploadComplete();
        }
      };

      xhr.onabort = () => {
        if (settled) return;
        settled = true;
        const err = new Error("Upload cancelado pelo usuário.");
        err.name = "AbortError";
        err.status = 499;
        err.errorCode = "UPLOAD_CANCELLED";
        err.guidance = "Você pode reenviar este arquivo sem reenviar os arquivos concluídos.";
        reject(err);
      };

      xhr.onerror = () => {
        if (settled) return;
        settled = true;
        const err = new Error("Falha de comunicação com o servidor local durante o upload.");
        err.status = 0;
        err.errorCode = "NETWORK_ERROR";
        err.guidance = "Verifique se o servidor EcoBI local está ativo e tente novamente.";
        reject(err);
      };

      xhr.onload = async () => {
        if (settled) return;
        let payload = null;
        try {
          payload = xhr.responseText ? JSON.parse(xhr.responseText) : {};
        } catch (_) {
          payload = xhr.responseText ? { detail: xhr.responseText } : {};
        }

        if (xhr.status === 401 && !_retriedAuth && typeof refreshSession === "function") {
          settled = true;
          try {
            const ok = await refreshSession();
            if (ok) {
              const retried = await uploadFileWithXhr({
                projectId,
                item,
                batchId,
                getAuthToken,
                refreshSession,
                onProgress,
                onUploadComplete,
                registerAbort,
                _retriedAuth: true,
              });
              resolve(retried);
              return;
            }
          } catch (authErr) {
            reject(authErr);
            return;
          }
          reject(createHttpError(401, payload, "Sessão expirada ou não autenticada."));
          return;
        }

        settled = true;
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(payload);
          return;
        }
        reject(createHttpError(xhr.status, payload));
      };

      const formData = new FormData();
      formData.append("file", item.file, item.name);
      xhr.send(formData);
    });
  }

  function createBatchImportController(options = {}) {
    let policy = {
      allowedExtensions: Array.from(DEFAULT_POLICY.allowedExtensions),
      maxFileSizeMb: DEFAULT_POLICY.maxFileSizeMb,
      maxFileSizeBytes: DEFAULT_POLICY.maxFileSizeBytes,
      maxBatchFiles: DEFAULT_POLICY.maxBatchFiles,
      maxConcurrency: DEFAULT_POLICY.maxConcurrency,
      supportsCancellation: true,
    };

    const getExistingDatasets = options.getExistingDatasets || (() => []);
    const computeSha256 = options.computeSha256 || defaultComputeFileSha256;
    const uploadFileTransport =
      options.uploadFileTransport ||
      ((transportArgs) =>
        uploadFileWithXhr({
          ...transportArgs,
          getAuthToken: options.getAuthToken,
          refreshSession: options.refreshSession,
        }));
    const onUpdate = options.onUpdate || (() => {});
    const onFileCompleted = options.onFileCompleted || (() => {});
    const onBatchFinished = options.onBatchFinished || (() => {});

    let items = [];
    let idSeq = 0;
    let isRunning = false;
    let cancelRequested = false;
    let activeBatchId = "";
    let lastBatchSummary = null;
    const abortHandles = new Map();

    function notify() {
      onUpdate({
        items: getItems(),
        summary: getSummary(),
        policy: getPolicy(),
        isRunning,
        lastBatchSummary,
      });
    }

    function getPolicy() {
      return {
        ...policy,
        allowedExtensions: Array.from(policy.allowedExtensions),
      };
    }

    function setPolicy(serverPolicy) {
      if (!serverPolicy || typeof serverPolicy !== "object") return getPolicy();
      const exts = Array.isArray(serverPolicy.allowed_extensions) && serverPolicy.allowed_extensions.length
        ? serverPolicy.allowed_extensions.map((e) => String(e).toLowerCase())
        : policy.allowedExtensions;
      const maxSizeMb = Number(serverPolicy.max_file_size_mb || policy.maxFileSizeMb);
      const maxSizeBytes = Number(serverPolicy.max_file_size_bytes || maxSizeMb * 1024 * 1024);
      const maxBatchFiles = Number(serverPolicy.max_batch_files || policy.maxBatchFiles);
      const maxConcurrency = Math.max(1, Math.min(4, Number(serverPolicy.max_concurrency || policy.maxConcurrency)));

      policy = {
        allowedExtensions: exts,
        maxFileSizeMb: maxSizeMb,
        maxFileSizeBytes: maxSizeBytes,
        maxBatchFiles: maxBatchFiles,
        maxConcurrency: maxConcurrency,
        supportsCancellation: serverPolicy.supports_cancellation !== false,
      };
      notify();
      return getPolicy();
    }

    function getItems() {
      return items.map((item) => ({ ...item }));
    }

    function getSummary() {
      let total = items.length;
      let valid = 0;
      let invalid = 0;
      let waiting = 0;
      let queued = 0;
      let active = 0;
      let completed = 0;
      let rejected = 0;
      let failed = 0;
      let cancelled = 0;

      for (const item of items) {
        switch (item.status) {
          case STATES.WAITING:
            valid += 1;
            waiting += 1;
            break;
          case STATES.VALIDATING:
            active += 1;
            break;
          case STATES.QUEUED:
            valid += 1;
            queued += 1;
            break;
          case STATES.UPLOADING:
          case STATES.PROCESSING:
            valid += 1;
            active += 1;
            break;
          case STATES.COMPLETED:
            valid += 1;
            completed += 1;
            break;
          case STATES.REJECTED:
            invalid += 1;
            rejected += 1;
            break;
          case STATES.FAILED:
            failed += 1;
            break;
          case STATES.CANCELLED:
            cancelled += 1;
            break;
          default:
            break;
        }
      }

      const error = rejected + failed;
      const retryable = failed + cancelled;
      const pending = waiting + queued + active;
      const readyToSend = waiting;

      return {
        total,
        valid,
        invalid,
        waiting,
        queued,
        active,
        completed,
        rejected,
        failed,
        cancelled,
        error,
        retryable,
        pending,
        readyToSend,
        isRunning,
        batchId: activeBatchId,
      };
    }

    function findExistingDatasetByHash(sha256) {
      if (!sha256) return null;
      const existing = getExistingDatasets() || [];
      return existing.find((ds) => (ds.file_hash || ds.sha256_hash) === sha256) || null;
    }

    function revalidateQueueDuplicates() {
      const seenHashes = new Map();
      for (const item of items) {
        if (item.status === STATES.COMPLETED && item.sha256) {
          seenHashes.set(item.sha256, item);
        }
      }

      for (const item of items) {
        if (item.status === STATES.COMPLETED || item.status === STATES.UPLOADING || item.status === STATES.PROCESSING) {
          continue;
        }
        if (item.errorCode === "DUPLICATE_IN_QUEUE" && item.sha256 && !seenHashes.has(item.sha256) && !item.allowDuplicate) {
          const existingDs = findExistingDatasetByHash(item.sha256);
          if (!existingDs) {
            item.status = STATES.WAITING;
            item.error = "";
            item.errorCode = "";
            item.guidance = "";
            item.duplicateWarning = null;
          }
        }
        if (item.status === STATES.WAITING && item.sha256) {
          if (seenHashes.has(item.sha256) && !item.allowDuplicate) {
            const first = seenHashes.get(item.sha256);
            item.status = STATES.REJECTED;
            item.errorCode = "DUPLICATE_IN_QUEUE";
            item.error = `Conteúdo duplicado na fila (idêntico a "${first.name}").`;
            item.guidance = "Remova a cópia ou clique em 'Permitir cópia' caso deseje importar ambos.";
            item.duplicateWarning = {
              source: "queue",
              filename: first.name,
              sha256: item.sha256,
            };
          } else {
            seenHashes.set(item.sha256, item);
          }
        }
      }
    }

    async function validateSingleItem(item) {
      const ext = getFileExtension(item.name);
      if (ext === ".xls") {
        item.status = STATES.REJECTED;
        item.errorCode = "UNSUPPORTED_FORMAT";
        item.error = "Formato .xls legado não suportado pelo motor atual.";
        item.guidance = "Converta a planilha para .xlsx ou exporte como .csv antes de importar.";
        return;
      }

      if (!policy.allowedExtensions.includes(ext)) {
        item.status = STATES.REJECTED;
        item.errorCode = "UNSUPPORTED_FORMAT";
        item.error = `Formato "${ext || "desconhecido"}" não aceito.`;
        item.guidance = `Envie apenas arquivos nos formatos ${policy.allowedExtensions.join(" ou ")}.`;
        return;
      }

      if (item.size <= 0) {
        item.status = STATES.REJECTED;
        item.errorCode = "EMPTY_FILE";
        item.error = "O arquivo está vazio (0 bytes).";
        item.guidance = "Selecione um arquivo com cabeçalho e ao menos uma linha de dados.";
        return;
      }

      if (item.size > policy.maxFileSizeBytes) {
        item.status = STATES.REJECTED;
        item.errorCode = "FILE_TOO_LARGE";
        item.error = `Excede o limite de ${policy.maxFileSizeMb} MB (${formatBytes(item.size)}).`;
        item.guidance = `Divida os dados em arquivos menores que ${policy.maxFileSizeMb} MB.`;
        return;
      }

      const activePoolCount = items.filter(
        (entry) =>
          entry.status !== STATES.COMPLETED &&
          entry.status !== STATES.REJECTED &&
          entry.id !== item.id
      ).length;
      if (activePoolCount >= policy.maxBatchFiles) {
        item.status = STATES.REJECTED;
        item.errorCode = "BATCH_LIMIT_EXCEEDED";
        item.error = `Limite de ${policy.maxBatchFiles} arquivos por lote excedido.`;
        item.guidance = "Importe o lote atual primeiro ou remova outros itens antes de adicionar este arquivo.";
        return;
      }

      try {
        item.sha256 = await computeSha256(item.file);
      } catch (_) {
        item.sha256 = "";
      }

      if (item.sha256 && !item.allowDuplicate) {
        const existingDs = findExistingDatasetByHash(item.sha256);
        if (existingDs) {
          item.status = STATES.REJECTED;
          item.errorCode = "DUPLICATE_DATASET";
          item.error = `Arquivo já importado neste projeto como "${existingDs.filename}".`;
          item.guidance = "O conteúdo (SHA-256) é idêntico ao dataset existente. Confirme 'Permitir cópia' somente se precisar duplicar.";
          item.duplicateWarning = {
            source: "project",
            datasetId: existingDs.id || existingDs.dataset_id,
            filename: existingDs.filename,
            createdAt: existingDs.created_at || "",
            sha256: item.sha256,
          };
          return;
        }

        const dupInQueue = items.find(
          (other) =>
            other.id !== item.id &&
            other.sha256 &&
            other.sha256 === item.sha256 &&
            (other.status === STATES.WAITING ||
              other.status === STATES.QUEUED ||
              other.status === STATES.UPLOADING ||
              other.status === STATES.PROCESSING ||
              other.status === STATES.COMPLETED)
        );
        if (dupInQueue) {
          item.status = STATES.REJECTED;
          item.errorCode = "DUPLICATE_IN_QUEUE";
          item.error = `Conteúdo idêntico (SHA-256) ao arquivo "${dupInQueue.name}" já presente na fila.`;
          item.guidance = "Remova o item duplicado ou clique em 'Permitir cópia' se quiser enviá-lo separadamente.";
          item.duplicateWarning = {
            source: "queue",
            filename: dupInQueue.name,
            sha256: item.sha256,
          };
          return;
        }
      }

      item.status = STATES.WAITING;
      item.error = "";
      item.errorCode = "";
      item.guidance = "";
      item.duplicateWarning = null;
    }

    async function addFiles(fileList) {
      const incoming = Array.from(fileList || []).filter(Boolean);
      if (incoming.length === 0) return [];

      const created = incoming.map((file) => {
        idSeq += 1;
        const name = String(file.name || `arquivo_${idSeq}.csv`);
        return {
          id: `imp_${Date.now().toString(36)}_${idSeq}`,
          file,
          name,
          ext: getFileExtension(name),
          kind: getFileKind(name),
          size: Number(file.size || 0),
          sha256: "",
          status: STATES.VALIDATING,
          progress: 0,
          error: "",
          errorCode: "",
          guidance: "",
          allowDuplicate: false,
          duplicateWarning: null,
          dataset: null,
          qualityReport: null,
          detailsOpen: false,
        };
      });

      items.push(...created);
      notify();

      for (const item of created) {
        await validateSingleItem(item);
      }
      notify();
      return created.map((item) => ({ ...item }));
    }

    function allowDuplicateItem(itemId) {
      const target = items.find((item) => item.id === itemId);
      if (!target) return false;
      if (target.errorCode !== "DUPLICATE_DATASET" && target.errorCode !== "DUPLICATE_IN_QUEUE") {
        return false;
      }
      target.allowDuplicate = true;
      target.status = STATES.WAITING;
      target.error = "";
      target.errorCode = "";
      target.guidance = "Cópia autorizada manualmente pelo operador.";
      notify();
      return true;
    }

    function toggleItemDetails(itemId) {
      const target = items.find((item) => item.id === itemId);
      if (!target) return false;
      target.detailsOpen = !target.detailsOpen;
      notify();
      return target.detailsOpen;
    }

    function removeItem(itemId) {
      const idx = items.findIndex((item) => item.id === itemId);
      if (idx < 0) return false;
      const target = items[idx];
      if (target.status === STATES.UPLOADING || target.status === STATES.PROCESSING) {
        return false;
      }
      items.splice(idx, 1);
      revalidateQueueDuplicates();
      notify();
      return true;
    }

    function clearQueue() {
      if (isRunning) return false;
      items = [];
      lastBatchSummary = null;
      activeBatchId = "";
      notify();
      return true;
    }

    function refreshAgainstExistingDatasets() {
      for (const item of items) {
        if (item.status === STATES.WAITING && item.sha256 && !item.allowDuplicate) {
          const existingDs = findExistingDatasetByHash(item.sha256);
          if (existingDs) {
            item.status = STATES.REJECTED;
            item.errorCode = "DUPLICATE_DATASET";
            item.error = `Arquivo já importado neste projeto como "${existingDs.filename}".`;
            item.guidance = "O conteúdo (SHA-256) já existe no projeto selecionado.";
            item.duplicateWarning = {
              source: "project",
              datasetId: existingDs.id || existingDs.dataset_id,
              filename: existingDs.filename,
              createdAt: existingDs.created_at || "",
              sha256: item.sha256,
            };
          }
        } else if (item.errorCode === "DUPLICATE_DATASET" && item.sha256 && !item.allowDuplicate) {
          const existingDs = findExistingDatasetByHash(item.sha256);
          if (!existingDs) {
            item.status = STATES.WAITING;
            item.error = "";
            item.errorCode = "";
            item.guidance = "";
            item.duplicateWarning = null;
          }
        }
      }
      notify();
    }

    async function processItem(item, projectId, batchId) {
      if (cancelRequested) {
        item.status = STATES.CANCELLED;
        item.progress = 0;
        item.errorCode = "UPLOAD_CANCELLED";
        item.error = "Envio cancelado antes de iniciar.";
        item.guidance = "Clique em 'Tentar novamente com erro' para reenviar.";
        notify();
        return;
      }

      item.status = STATES.UPLOADING;
      item.progress = 8;
      item.error = "";
      item.errorCode = "";
      notify();

      try {
        const res = await uploadFileTransport({
          projectId,
          item,
          batchId,
          onProgress: (pct) => {
            if (item.status === STATES.UPLOADING) {
              item.progress = Math.max(8, Math.min(85, Math.round(Number(pct || 0) * 0.85)));
              notify();
            }
          },
          onUploadComplete: () => {
            if (!cancelRequested) {
              item.status = STATES.PROCESSING;
              item.progress = Math.max(item.progress, 92);
              notify();
            }
          },
          registerAbort: (abortFn) => {
            abortHandles.set(item.id, abortFn);
          },
        });

        abortHandles.delete(item.id);
        item.status = STATES.COMPLETED;
        item.progress = 100;
        item.dataset = (res && res.dataset) || res || null;
        item.qualityReport = (res && res.quality_report) || null;
        item.error = "";
        item.errorCode = "";
        item.guidance = item.dataset
          ? `${item.dataset.row_count ?? 0} linhas e ${item.dataset.column_count ?? 0} colunas ingeridas.`
          : "Dataset importado e auditado com sucesso.";
        notify();
        await onFileCompleted(item);
      } catch (err) {
        abortHandles.delete(item.id);
        const statusCode = Number((err && err.status) || 0);
        const errCode = (err && err.errorCode) || (err && err.payload && err.payload.error_code) || "";
        const errMsg = (err && err.message) || "Falha inesperada na importação.";
        const errGuidance = (err && err.guidance) || (err && err.payload && err.payload.guidance) || "";

        if (cancelRequested || statusCode === 499 || (err && err.name === "AbortError") || errCode === "UPLOAD_CANCELLED") {
          item.status = STATES.CANCELLED;
          item.progress = 0;
          item.errorCode = "UPLOAD_CANCELLED";
          item.error = errMsg || "Upload cancelado pelo operador.";
          item.guidance = errGuidance || "Use 'Tentar novamente com erro' para retomar este arquivo.";
        } else if (statusCode === 409 || errCode === "DUPLICATE_DATASET") {
          item.status = STATES.REJECTED;
          item.progress = 0;
          item.errorCode = "DUPLICATE_DATASET";
          item.error = errMsg;
          item.guidance = errGuidance || "Dataset duplicado no projeto. Confirme 'Permitir cópia' se precisar reimportar.";
          const existingDs = (err && err.existingDataset) || (err && err.payload && err.payload.existing_dataset);
          if (existingDs) {
            item.duplicateWarning = {
              source: "project",
              datasetId: existingDs.id,
              filename: existingDs.filename,
              createdAt: existingDs.created_at || "",
              sha256: item.sha256 || (err && err.payload && err.payload.file_hash) || "",
            };
          }
        } else if (statusCode === 400 || statusCode === 413) {
          item.status = STATES.REJECTED;
          item.progress = 0;
          item.errorCode = errCode || (statusCode === 413 ? "FILE_TOO_LARGE" : "VALIDATION_ERROR");
          item.error = errMsg;
          item.guidance = errGuidance || "Corrija o arquivo antes de tentar enviá-lo novamente.";
        } else {
          item.status = STATES.FAILED;
          item.progress = 0;
          item.errorCode = errCode || "PROCESSING_FAILED";
          item.error = errMsg;
          item.guidance = errGuidance || "Tente reenviar este arquivo sem impactar os arquivos concluídos.";
        }
        notify();
      }
    }

    async function startImport({ projectId }) {
      if (isRunning) return null;
      const targets = items.filter((item) => item.status === STATES.WAITING);
      if (targets.length === 0) {
        return getSummary();
      }

      isRunning = true;
      cancelRequested = false;
      activeBatchId = `batch_${Date.now().toString(36)}`;
      lastBatchSummary = null;

      for (const item of targets) {
        item.status = STATES.QUEUED;
        item.progress = 0;
        item.error = "";
      }
      notify();

      let cursor = 0;
      const workerCount = Math.min(policy.maxConcurrency, targets.length);

      async function workerLoop() {
        while (cursor < targets.length) {
          const idx = cursor;
          cursor += 1;
          const currentItem = targets[idx];
          if (!currentItem) continue;
          if (cancelRequested) {
            currentItem.status = STATES.CANCELLED;
            currentItem.progress = 0;
            currentItem.errorCode = "UPLOAD_CANCELLED";
            currentItem.error = "Upload cancelado antes do envio.";
            currentItem.guidance = "Clique em 'Tentar novamente com erro' para reenviar.";
            notify();
            continue;
          }
          await processItem(currentItem, projectId, activeBatchId);
        }
      }

      await Promise.all(Array.from({ length: workerCount }, () => workerLoop()));

      isRunning = false;
      const summary = getSummary();
      lastBatchSummary = {
        ...summary,
        finishedAt: new Date().toISOString(),
        itemsSnapshot: getItems(),
      };
      notify();
      await onBatchFinished(lastBatchSummary);
      return lastBatchSummary;
    }

    async function retryFailed({ projectId }) {
      if (isRunning) return null;
      let resetCount = 0;
      for (const item of items) {
        if (item.status === STATES.FAILED || item.status === STATES.CANCELLED) {
          item.status = STATES.WAITING;
          item.progress = 0;
          item.error = "";
          item.errorCode = "";
          item.guidance = "";
          resetCount += 1;
        }
      }
      if (resetCount === 0) return getSummary();
      notify();
      return startImport({ projectId });
    }

    function cancelImport() {
      if (!isRunning) return false;
      cancelRequested = true;
      for (const abortFn of abortHandles.values()) {
        try {
          abortFn();
        } catch (_) {
          // ignore
        }
      }
      for (const item of items) {
        if (item.status === STATES.QUEUED) {
          item.status = STATES.CANCELLED;
          item.progress = 0;
          item.errorCode = "UPLOAD_CANCELLED";
          item.error = "Envio cancelado pelo operador.";
          item.guidance = "Use 'Tentar novamente com erro' para enviar os itens cancelados.";
        }
      }
      notify();
      return true;
    }

    function dismissBatchSummary() {
      lastBatchSummary = null;
      notify();
    }

    return {
      STATES,
      STATE_META,
      addFiles,
      allowDuplicateItem,
      toggleItemDetails,
      removeItem,
      clearQueue,
      refreshAgainstExistingDatasets,
      startImport,
      retryFailed,
      cancelImport,
      dismissBatchSummary,
      setPolicy,
      getPolicy,
      getItems,
      getSummary,
      getLastBatchSummary: () => lastBatchSummary,
    };
  }

  return {
    STATES,
    STATE_META,
    DEFAULT_POLICY,
    formatBytes,
    getFileExtension,
    getFileKind,
    computeFileSha256: defaultComputeFileSha256,
    uploadFileWithXhr,
    createBatchImportController,
  };
});
