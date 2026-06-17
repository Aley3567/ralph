<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";

type LoopConfig = {
  id: string;
  name: string;
  prompt: string;
  max_iterations: number;
  termination_condition: string | null;
  working_directory: string;
  status: "pending" | "running" | "paused" | "completed" | "failed";
  current_iteration: number;
  template_id: string | null;
  created_at: string;
  updated_at: string;
};

type LoopResult = {
  run_id: string;
  config_id: string;
  iteration: number;
  prompt_used: string;
  result: string;
  status: "success" | "error";
  started_at: string;
  completed_at: string;
  metadata: Record<string, unknown>;
};

type ErrorDetail = {
  message?: string;
  action?: string;
};

type ConfigRequest = {
  name: string;
  prompt: string;
  max_iterations: number;
  termination_condition: string | null;
  working_directory: string;
};

type LoopTemplate = {
  id: string;
  name: string;
  description: string;
  prompt: string;
  max_iterations: number;
  termination_condition: string | null;
  working_directory: string;
  is_template: boolean;
  is_preset: boolean;
  created_at: string;
  updated_at: string;
};

const configs = ref<LoopConfig[]>([]);
const templates = ref<LoopTemplate[]>([]);
const loading = ref(true);
const templatesLoading = ref(true);
const saving = ref(false);
const deletingId = ref<string | null>(null);
const templateActionId = ref<string | null>(null);
const editingId = ref<string | null>(null);
const selectedConfigId = ref<string | null>(null);
const results = ref<LoopResult[]>([]);
const loadingResults = ref(false);
const errorMessage = ref("");

const form = reactive({
  name: "",
  prompt: "",
  max_iterations: 3,
  termination_condition: "",
  working_directory: "",
});
let resultPollTimer: ReturnType<typeof setInterval> | null = null;

const formTitle = computed(() => (editingId.value ? "Edit loop config" : "Create loop config"));
const submitLabel = computed(() => (editingId.value ? "Save changes" : "Create config"));
const selectedConfig = computed(
  () => configs.value.find((config) => config.id === selectedConfigId.value) ?? null,
);

onMounted(() => {
  void refreshAll();
});

onBeforeUnmount(() => {
  stopResultPolling();
});
async function refreshAll() {
  await Promise.all([loadConfigs(), loadTemplates()]);
}

async function loadConfigs() {
  loading.value = true;
  errorMessage.value = "";

  try {
    configs.value = await requestJson<LoopConfig[]>("/api/configs", undefined, "Unable to load loop configs.");
    if (selectedConfigId.value && !configs.value.some((config) => config.id === selectedConfigId.value)) {
      selectedConfigId.value = null;
      results.value = [];
    }
    syncResultPolling();
  } catch (error) {
    errorMessage.value = formatError(error, "Unable to load loop configs.");
  } finally {
    loading.value = false;
  }
}

async function selectConfig(config: LoopConfig) {
  selectedConfigId.value = config.id;
  await loadResults(config.id);
  syncResultPolling();
}

async function loadResults(configId: string) {
  loadingResults.value = true;
  errorMessage.value = "";

  try {
    results.value = await requestJson<LoopResult[]>(
      `/api/configs/${configId}/results`,
      undefined,
      "Unable to load loop results.",
    );
  } catch (error) {
    errorMessage.value = formatError(error, "Unable to load loop results.");
  } finally {
    loadingResults.value = false;
  }
}

async function refreshSelectedLoop() {
  if (selectedConfigId.value === null) {
    stopResultPolling();
    return;
  }

  const configId = selectedConfigId.value;
  errorMessage.value = "";

  try {
    const updated = await requestJson<LoopConfig>(
      `/api/configs/${configId}`,
      undefined,
      "Unable to load loop config.",
    );
    const existingIndex = configs.value.findIndex((config) => config.id === updated.id);
    if (existingIndex >= 0) {
      configs.value.splice(existingIndex, 1, updated);
    }
    await loadResults(configId);
    syncResultPolling();
  } catch (error) {
    errorMessage.value = formatError(error, "Unable to load loop config.");
  }
}

async function loadTemplates() {
  templatesLoading.value = true;
  errorMessage.value = "";

  try {
    templates.value = await requestJson<LoopTemplate[]>("/api/templates", undefined, "Unable to load templates.");
  } catch (error) {
    errorMessage.value = formatError(error, "Unable to load templates.");
  } finally {
    templatesLoading.value = false;
  }
}

async function submitConfig() {
  saving.value = true;
  errorMessage.value = "";

  const payload: ConfigRequest = {
    name: form.name.trim(),
    prompt: form.prompt.trim(),
    max_iterations: Number(form.max_iterations),
    termination_condition: form.termination_condition.trim() || null,
    working_directory: form.working_directory.trim(),
  };

  try {
    const saved = await requestJson<LoopConfig>(
      editingId.value ? `/api/configs/${editingId.value}` : "/api/configs",
      {
        method: editingId.value ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      "Unable to save loop config.",
    );
    const existingIndex = configs.value.findIndex((config) => config.id === saved.id);
    if (existingIndex >= 0) {
      configs.value.splice(existingIndex, 1, saved);
    } else {
      configs.value.push(saved);
    }

    resetForm();
  } catch (error) {
    errorMessage.value = formatError(error, "Unable to save loop config.");
  } finally {
    saving.value = false;
  }
}

async function useTemplate(template: LoopTemplate) {
  templateActionId.value = `use:${template.id}`;
  errorMessage.value = "";

  try {
    configs.value.push(
      await requestJson<LoopConfig>(
        `/api/configs/from-template/${template.id}`,
        { method: "POST" },
        "Unable to create config from template.",
      ),
    );
  } catch (error) {
    errorMessage.value = formatError(error, "Unable to create config from template.");
  } finally {
    templateActionId.value = null;
  }
}

async function cloneTemplate(template: LoopTemplate) {
  templateActionId.value = `clone:${template.id}`;
  errorMessage.value = "";

  try {
    templates.value.push(
      await requestJson<LoopTemplate>(
        `/api/templates/${template.id}/clone`,
        { method: "POST" },
        "Unable to clone template.",
      ),
    );
  } catch (error) {
    errorMessage.value = formatError(error, "Unable to clone template.");
  } finally {
    templateActionId.value = null;
  }
}

async function deleteTemplate(template: LoopTemplate) {
  templateActionId.value = `delete:${template.id}`;
  errorMessage.value = "";

  try {
    const response = await fetch(`/api/templates/${template.id}`, { method: "DELETE" });
    if (!response.ok) {
      throw new Error(await responseErrorMessage(response, "Unable to delete template."));
    }
    templates.value = templates.value.filter((item) => item.id !== template.id);
  } catch (error) {
    errorMessage.value = formatError(error, "Unable to delete template.");
  } finally {
    templateActionId.value = null;
  }
}

function editConfig(config: LoopConfig) {
  editingId.value = config.id;
  form.name = config.name;
  form.prompt = config.prompt;
  form.max_iterations = config.max_iterations;
  form.termination_condition = config.termination_condition ?? "";
  form.working_directory = config.working_directory;
}

async function deleteConfig(config: LoopConfig) {
  deletingId.value = config.id;
  errorMessage.value = "";

  try {
    const response = await fetch(`/api/configs/${config.id}`, { method: "DELETE" });
    if (!response.ok) {
      throw new Error(await responseErrorMessage(response, "Unable to delete loop config."));
    }
    configs.value = configs.value.filter((item) => item.id !== config.id);
    if (editingId.value === config.id) {
      resetForm();
    }
    if (selectedConfigId.value === config.id) {
      selectedConfigId.value = null;
      results.value = [];
      stopResultPolling();
    }
  } catch (error) {
    errorMessage.value = formatError(error, "Unable to delete loop config.");
  } finally {
    deletingId.value = null;
  }
}

function resetForm() {
  editingId.value = null;
  form.name = "";
  form.prompt = "";
  form.max_iterations = 3;
  form.termination_condition = "";
  form.working_directory = "";
}

function formatDuration(result: LoopResult) {
  const started = new Date(result.started_at).getTime();
  const completed = new Date(result.completed_at).getTime();
  if (Number.isNaN(started) || Number.isNaN(completed)) {
    return "unknown duration";
  }
  const seconds = Math.max(0, Math.round((completed - started) / 1000));
  return `${seconds}s`;
}

async function requestJson<T>(url: string, init: RequestInit | undefined, fallback: string): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, fallback));
  }
  return (await response.json()) as T;
}

async function responseErrorMessage(response: Response, fallback: string) {
  try {
    const body = (await response.json()) as { detail?: string | ErrorDetail };
    if (typeof body.detail === "string") {
      return body.detail;
    }
    if (body.detail?.message) {
      return [body.detail.message, body.detail.action].filter(Boolean).join(" ");
    }
  } catch {
    return fallback;
  }
  return fallback;
}

function formatError(error: unknown, fallback: string) {
  if (error instanceof TypeError) {
    return "Server unreachable. Retrying is available when the backend is back online.";
  }
  return error instanceof Error ? error.message : fallback;
}

function isParseError(result: LoopResult) {
  return result.metadata.parse_error === true;
}

function syncResultPolling() {
  if (selectedConfig.value?.status === "running") {
    startResultPolling();
  } else {
    stopResultPolling();
  }
}

function startResultPolling() {
  if (resultPollTimer !== null || selectedConfigId.value === null) {
    return;
  }
  resultPollTimer = setInterval(() => {
    void refreshSelectedLoop();
  }, 3000);
}

function stopResultPolling() {
  if (resultPollTimer === null) {
    return;
  }
  clearInterval(resultPollTimer);
  resultPollTimer = null;
}
</script>

<template>
  <main class="shell">
    <header class="masthead">
      <div>
        <p class="eyebrow">Ralph</p>
        <h1>Claude loop dashboard</h1>
      </div>
      <button class="secondary-button" type="button" @click="refreshAll">Refresh</button>
    </header>

    <div v-if="errorMessage" class="error" role="alert">
      <span>{{ errorMessage }}</span>
      <button class="ghost-button" type="button" data-test="retry-error" @click="refreshAll">Retry</button>
    </div>

    <section class="workspace" aria-label="Loop configuration workspace">
      <form class="editor" @submit.prevent="submitConfig">
        <div class="section-header">
          <h2>{{ formTitle }}</h2>
          <button v-if="editingId" class="ghost-button" type="button" @click="resetForm">Cancel edit</button>
        </div>

        <label for="config-name">Name</label>
        <input id="config-name" v-model="form.name" required autocomplete="off" />

        <label for="config-prompt">Prompt</label>
        <textarea id="config-prompt" v-model="form.prompt" required rows="7" />

        <div class="field-grid">
          <div>
            <label for="config-max-iterations">Max iterations</label>
            <input
              id="config-max-iterations"
              v-model.number="form.max_iterations"
              min="1"
              required
              type="number"
            />
          </div>
          <div>
            <label for="config-termination-condition">Termination condition</label>
            <input id="config-termination-condition" v-model="form.termination_condition" />
          </div>
        </div>

        <label for="config-working-directory">Working directory</label>
        <input id="config-working-directory" v-model="form.working_directory" required />

        <button class="primary-button" type="submit" :disabled="saving">
          {{ saving ? "Saving..." : submitLabel }}
        </button>
      </form>

      <section class="dashboard" aria-labelledby="dashboard-heading">
        <div class="section-header">
          <div>
            <p class="section-kicker">Dashboard</p>
            <h2 id="dashboard-heading">Loop configs</h2>
          </div>
          <span class="count">{{ configs.length }}</span>
        </div>

        <p v-if="loading" class="muted">Loading loop configs...</p>
        <p v-else-if="configs.length === 0" class="empty">No loop configs yet.</p>

        <div v-else class="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Status</th>
                <th scope="col">Iterations</th>
                <th scope="col">Working directory</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="config in configs" :key="config.id">
                <td>
                  <strong>{{ config.name }}</strong>
                  <span>{{ config.prompt }}</span>
                </td>
                <td><span class="status">{{ config.status }}</span></td>
                <td>{{ config.current_iteration }} / {{ config.max_iterations }}</td>
                <td class="path">{{ config.working_directory }}</td>
                <td class="actions">
                  <button
                    class="ghost-button"
                    type="button"
                    :data-test="`view-${config.id}`"
                    @click="selectConfig(config)"
                  >
                    View
                  </button>
                  <button
                    class="ghost-button"
                    type="button"
                    :data-test="`edit-${config.id}`"
                    @click="editConfig(config)"
                  >
                    Edit
                  </button>
                  <button
                    class="danger-button"
                    type="button"
                    :data-test="`delete-${config.id}`"
                    :disabled="deletingId === config.id"
                    @click="deleteConfig(config)"
                  >
                    {{ deletingId === config.id ? "Deleting..." : "Delete" }}
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <section v-if="selectedConfig" class="result-detail" aria-labelledby="result-detail-heading">
          <div class="section-header">
            <div>
              <p class="section-kicker">Loop Detail</p>
              <h2 id="result-detail-heading">{{ selectedConfig.name }}</h2>
            </div>
            <span class="progress">
              Iteration {{ selectedConfig.current_iteration }} / {{ selectedConfig.max_iterations }}
            </span>
          </div>

          <p v-if="loadingResults" class="muted">Loading loop results...</p>
          <p v-else-if="results.length === 0" class="empty">
            No results yet. Run /ralph run {{ selectedConfig.id }} to start this loop.
          </p>

          <div v-else class="result-list">
            <article v-for="result in results" :key="`${result.run_id}-${result.iteration}`" class="result-card">
              <div class="result-card-header">
                <strong>Iteration {{ result.iteration }}</strong>
                <span class="status">{{ isParseError(result) ? "Parse error" : result.status }}</span>
                <span class="duration">{{ formatDuration(result) }}</span>
              </div>
              <p>{{ result.result }}</p>
              <p v-if="isParseError(result)" class="parse-path">{{ result.metadata.path }}</p>
            </article>
          </div>
        </section>
      </section>

      <section class="templates-panel" aria-labelledby="templates-heading">
        <div class="section-header">
          <div>
            <p class="section-kicker">Templates</p>
            <h2 id="templates-heading">Template library</h2>
          </div>
          <span class="count">{{ templates.length }}</span>
        </div>

        <p v-if="templatesLoading" class="muted">Loading templates...</p>
        <p v-else-if="templates.length === 0" class="empty">No templates yet.</p>

        <div v-else class="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Template</th>
                <th scope="col">Iterations</th>
                <th scope="col">Working directory</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="template in templates" :key="template.id">
                <td>
                  <div class="template-title">
                    <strong>{{ template.name }}</strong>
                    <span v-if="template.is_preset" class="preset-badge">Preset</span>
                  </div>
                  <span>{{ template.description }}</span>
                </td>
                <td>{{ template.max_iterations }}</td>
                <td class="path">{{ template.working_directory }}</td>
                <td class="actions">
                  <button
                    class="ghost-button"
                    type="button"
                    :data-test="`use-${template.id}`"
                    :disabled="templateActionId === `use:${template.id}`"
                    @click="useTemplate(template)"
                  >
                    {{ templateActionId === `use:${template.id}` ? "Using..." : "Use" }}
                  </button>
                  <button
                    class="ghost-button"
                    type="button"
                    :data-test="`clone-${template.id}`"
                    :disabled="templateActionId === `clone:${template.id}`"
                    @click="cloneTemplate(template)"
                  >
                    {{ templateActionId === `clone:${template.id}` ? "Cloning..." : "Clone" }}
                  </button>
                  <button
                    class="danger-button"
                    type="button"
                    :data-test="`delete-${template.id}`"
                    :disabled="template.is_preset || templateActionId === `delete:${template.id}`"
                    @click="deleteTemplate(template)"
                  >
                    {{ templateActionId === `delete:${template.id}` ? "Deleting..." : "Delete" }}
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </section>
  </main>
</template>

<style scoped>
:global(*) {
  box-sizing: border-box;
}

:global(body) {
  margin: 0;
  background: #f5f6f2;
}

.shell {
  min-height: 100vh;
  padding: 32px;
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  color: #172026;
  background:
    linear-gradient(180deg, rgba(57, 107, 83, 0.08), rgba(57, 107, 83, 0) 260px),
    #f5f6f2;
}

.masthead {
  display: flex;
  align-items: end;
  justify-content: space-between;
  gap: 20px;
  width: min(1180px, 100%);
  margin: 0 auto 24px;
}

.eyebrow,
.section-kicker {
  margin: 0 0 6px;
  color: #396b53;
  font-size: 0.78rem;
  font-weight: 800;
  text-transform: uppercase;
}

h1,
h2 {
  margin: 0;
  line-height: 1.15;
  letter-spacing: 0;
}

h1 {
  font-size: 2rem;
}

h2 {
  font-size: 1.05rem;
}

.workspace {
  display: grid;
  grid-template-columns: minmax(320px, 420px) minmax(0, 1fr);
  gap: 20px;
  width: min(1180px, 100%);
  margin: 0 auto;
  align-items: start;
}

.editor,
.dashboard,
.templates-panel {
  border: 1px solid #d8ddd4;
  border-radius: 8px;
  background: #ffffff;
  box-shadow: 0 12px 32px rgba(23, 32, 38, 0.06);
}

.editor {
  display: grid;
  gap: 12px;
  padding: 20px;
}

.dashboard,
.templates-panel {
  min-width: 0;
  padding: 20px;
}

.templates-panel {
  grid-column: 1 / -1;
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}

label {
  color: #3f4b53;
  font-size: 0.86rem;
  font-weight: 700;
}

input,
textarea {
  width: 100%;
  border: 1px solid #ccd5dd;
  border-radius: 6px;
  padding: 10px 11px;
  color: #172026;
  font: inherit;
  background: #fbfcfd;
}

textarea {
  resize: vertical;
}

input:focus,
textarea:focus,
button:focus-visible {
  outline: 3px solid rgba(59, 130, 246, 0.24);
  outline-offset: 2px;
  border-color: #3b82f6;
}

.field-grid {
  display: grid;
  grid-template-columns: 120px minmax(0, 1fr);
  gap: 12px;
}

.field-grid > div {
  min-width: 0;
}

button {
  min-height: 38px;
  border: 1px solid transparent;
  border-radius: 6px;
  padding: 0 14px;
  font: inherit;
  font-weight: 800;
  cursor: pointer;
}

button:disabled {
  cursor: wait;
  opacity: 0.62;
}

.primary-button {
  color: #ffffff;
  background: #245a45;
}

.secondary-button,
.ghost-button {
  color: #24313a;
  border-color: #cfd8df;
  background: #ffffff;
}

.danger-button {
  color: #7f1d1d;
  border-color: #f0c5c5;
  background: #fff5f5;
}

.count {
  display: inline-grid;
  min-width: 34px;
  height: 34px;
  place-items: center;
  border-radius: 999px;
  color: #214e3d;
  font-weight: 900;
  background: #e9f3ed;
}

.muted,
.empty {
  margin: 16px 0 0;
  color: #64727b;
}

.error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: min(1180px, 100%);
  margin: 0 auto 16px;
  border: 1px solid #f0c5c5;
  border-radius: 8px;
  padding: 12px 14px;
  color: #7f1d1d;
  background: #fff5f5;
}

.error span {
  min-width: 0;
}

.table-wrap {
  overflow-x: auto;
}

.result-detail {
  margin-top: 24px;
  border-top: 1px solid #edf0ec;
  padding-top: 20px;
}

.progress {
  border-radius: 999px;
  padding: 6px 10px;
  color: #214e3d;
  font-weight: 900;
  background: #e9f3ed;
}

.result-list {
  display: grid;
  gap: 12px;
}

.result-card {
  border: 1px solid #d8ddd4;
  border-radius: 8px;
  padding: 14px;
  background: #fbfcfd;
}

.result-card-header {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.result-card p {
  margin: 10px 0 0;
  color: #24313a;
  white-space: pre-wrap;
}

.result-card .parse-path {
  color: #7f1d1d;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  overflow-wrap: anywhere;
}

.duration {
  color: #5e6c75;
  font-weight: 800;
}

table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
}

th,
td {
  border-bottom: 1px solid #edf0ec;
  padding: 12px 10px;
  text-align: left;
  vertical-align: top;
}

th {
  color: #56636c;
  font-size: 0.78rem;
  text-transform: uppercase;
}

td strong,
td span {
  display: block;
}

td span {
  margin-top: 4px;
  color: #5e6c75;
  overflow-wrap: anywhere;
}

.status {
  display: inline-block;
  margin: 0;
  border-radius: 999px;
  padding: 4px 9px;
  color: #17416b;
  font-weight: 800;
  background: #e8f1fb;
}

.template-title {
  display: flex;
  align-items: center;
  gap: 8px;
}

.preset-badge {
  display: inline-block;
  margin: 0;
  border-radius: 999px;
  padding: 3px 8px;
  color: #245a45;
  font-size: 0.74rem;
  font-weight: 900;
  background: #e9f3ed;
}

.path {
  color: #47545d;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  overflow-wrap: anywhere;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

@media (max-width: 900px) {
  .shell {
    padding: 20px;
  }

  .masthead,
  .workspace {
    width: 100%;
  }

  .workspace {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 620px) {
  .masthead,
  .section-header,
  .actions {
    align-items: stretch;
    flex-direction: column;
  }

  .field-grid {
    grid-template-columns: 1fr;
  }

  table {
    min-width: 760px;
  }
}
</style>
