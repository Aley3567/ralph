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
const configFilters = reactive({
  status: "",
  template_id: "",
  from: "",
  to: "",
  q: "",
});
let resultPollTimer: ReturnType<typeof setInterval> | null = null;

const formTitle = computed(() => (editingId.value ? "Edit loop config" : "Create loop config"));
const submitLabel = computed(() => (editingId.value ? "Save changes" : "Create config"));
const selectedConfig = computed(
  () => configs.value.find((config) => config.id === selectedConfigId.value) ?? null,
);
const groupedResults = computed(() => {
  const groups = new Map<string, LoopResult[]>();
  for (const result of results.value) {
    const group = groups.get(result.run_id) ?? [];
    group.push(result);
    groups.set(result.run_id, group);
  }
  return Array.from(groups.entries()).map(([runId, runResults]) => ({
    runId,
    results: runResults,
  }));
});
const resultStats = computed(() => {
  const totalIterations = results.value.length;
  const totalDurationSeconds = results.value.reduce(
    (total, result) => total + durationSeconds(result),
    0,
  );
  return {
    totalIterations,
    successCount: results.value.filter((result) => result.status === "success").length,
    failureCount: results.value.filter((result) => result.status !== "success").length,
    totalDurationSeconds,
    averageDurationSeconds: totalIterations === 0 ? 0 : totalDurationSeconds / totalIterations,
  };
});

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
    const response = await fetch(configListUrl());
    if (!response.ok) {
      throw new Error("Unable to load loop configs.");
    }
    configs.value = await response.json();
    if (selectedConfigId.value && !configs.value.some((config) => config.id === selectedConfigId.value)) {
      selectedConfigId.value = null;
      results.value = [];
    }
    syncResultPolling();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "Unable to load loop configs.";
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
    const response = await fetch(`/api/configs/${configId}/results`);
    if (!response.ok) {
      throw new Error("Unable to load loop results.");
    }
    results.value = await response.json();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "Unable to load loop results.";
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
    const response = await fetch(`/api/configs/${configId}`);
    if (!response.ok) {
      throw new Error("Unable to load loop config.");
    }
    const updated = (await response.json()) as LoopConfig;
    const existingIndex = configs.value.findIndex((config) => config.id === updated.id);
    if (existingIndex >= 0) {
      configs.value.splice(existingIndex, 1, updated);
    }
    await loadResults(configId);
    syncResultPolling();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "Unable to load loop config.";
  }
}

async function loadTemplates() {
  templatesLoading.value = true;
  errorMessage.value = "";

  try {
    const response = await fetch("/api/templates");
    if (!response.ok) {
      throw new Error("Unable to load templates.");
    }
    templates.value = await response.json();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "Unable to load templates.";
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
    const response = await fetch(editingId.value ? `/api/configs/${editingId.value}` : "/api/configs", {
      method: editingId.value ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      throw new Error("Unable to save loop config.");
    }

    const saved = (await response.json()) as LoopConfig;
    const existingIndex = configs.value.findIndex((config) => config.id === saved.id);
    if (existingIndex >= 0) {
      configs.value.splice(existingIndex, 1, saved);
    } else {
      configs.value.push(saved);
    }

    resetForm();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "Unable to save loop config.";
  } finally {
    saving.value = false;
  }
}

async function useTemplate(template: LoopTemplate) {
  templateActionId.value = `use:${template.id}`;
  errorMessage.value = "";

  try {
    const response = await fetch(`/api/configs/from-template/${template.id}`, { method: "POST" });
    if (!response.ok) {
      throw new Error("Unable to create config from template.");
    }
    configs.value.push((await response.json()) as LoopConfig);
  } catch (error) {
    errorMessage.value =
      error instanceof Error ? error.message : "Unable to create config from template.";
  } finally {
    templateActionId.value = null;
  }
}

async function cloneTemplate(template: LoopTemplate) {
  templateActionId.value = `clone:${template.id}`;
  errorMessage.value = "";

  try {
    const response = await fetch(`/api/templates/${template.id}/clone`, { method: "POST" });
    if (!response.ok) {
      throw new Error("Unable to clone template.");
    }
    templates.value.push((await response.json()) as LoopTemplate);
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "Unable to clone template.";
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
      throw new Error("Unable to delete template.");
    }
    templates.value = templates.value.filter((item) => item.id !== template.id);
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "Unable to delete template.";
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
      throw new Error("Unable to delete loop config.");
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
    errorMessage.value = error instanceof Error ? error.message : "Unable to delete loop config.";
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
  return formatSeconds(durationSeconds(result));
}

function formatSeconds(seconds: number) {
  return `${Math.round(seconds)}s`;
}

function durationSeconds(result: LoopResult) {
  const started = new Date(result.started_at).getTime();
  const completed = new Date(result.completed_at).getTime();
  return Math.max(0, Math.round((completed - started) / 1000));
}

function configListUrl() {
  const params = new URLSearchParams();
  if (configFilters.status) {
    params.set("status", configFilters.status);
  }
  if (configFilters.template_id) {
    params.set("template_id", configFilters.template_id);
  }
  if (configFilters.from) {
    params.set("from", configFilters.from);
  }
  if (configFilters.to) {
    params.set("to", configFilters.to);
  }
  if (configFilters.q.trim()) {
    params.set("q", configFilters.q.trim());
  }
  const query = params.toString();
  return query ? `/api/configs?${query}` : "/api/configs";
}

function exportHref(format: "json" | "markdown") {
  if (selectedConfigId.value === null) {
    return "#";
  }
  return `/api/configs/${selectedConfigId.value}/export?format=${format}`;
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

    <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>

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

        <div class="filter-bar" aria-label="Config filters">
          <div>
            <label for="config-status-filter">Status</label>
            <select id="config-status-filter" v-model="configFilters.status">
              <option value="">All</option>
              <option value="pending">Pending</option>
              <option value="running">Running</option>
              <option value="paused">Paused</option>
              <option value="completed">Completed</option>
              <option value="failed">Failed</option>
            </select>
          </div>
          <div>
            <label for="config-template-filter">Template</label>
            <select id="config-template-filter" v-model="configFilters.template_id">
              <option value="">All</option>
              <option v-for="template in templates" :key="template.id" :value="template.id">
                {{ template.name }}
              </option>
            </select>
          </div>
          <div>
            <label for="config-from-filter">From</label>
            <input id="config-from-filter" v-model="configFilters.from" type="date" />
          </div>
          <div>
            <label for="config-to-filter">To</label>
            <input id="config-to-filter" v-model="configFilters.to" type="date" />
          </div>
          <div>
            <label for="config-search-filter">Search</label>
            <input id="config-search-filter" v-model="configFilters.q" type="search" />
          </div>
          <button
            class="secondary-button"
            type="button"
            data-test="apply-config-filters"
            @click="loadConfigs"
          >
            Apply
          </button>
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

          <div class="detail-actions">
            <a
              class="ghost-link"
              :href="exportHref('json')"
              :download="`ralph-${selectedConfig.id}-results.json`"
              :data-test="`export-json-${selectedConfig.id}`"
            >
              Export JSON
            </a>
            <a
              class="ghost-link"
              :href="exportHref('markdown')"
              :download="`ralph-${selectedConfig.id}-results.md`"
              :data-test="`export-markdown-${selectedConfig.id}`"
            >
              Export Markdown
            </a>
          </div>

          <p v-if="loadingResults" class="muted">Loading loop results...</p>
          <p v-else-if="results.length === 0" class="empty">No results yet.</p>

          <div v-else>
            <dl class="stats-grid">
              <div>
                <dt>Total iterations</dt>
                <dd>{{ resultStats.totalIterations }}</dd>
              </div>
              <div>
                <dt>Success</dt>
                <dd>{{ resultStats.successCount }}</dd>
              </div>
              <div>
                <dt>Failures</dt>
                <dd>{{ resultStats.failureCount }}</dd>
              </div>
              <div>
                <dt>Total duration</dt>
                <dd>{{ formatSeconds(resultStats.totalDurationSeconds) }}</dd>
              </div>
              <div>
                <dt>Average time</dt>
                <dd>{{ formatSeconds(resultStats.averageDurationSeconds) }}</dd>
              </div>
            </dl>

            <div class="result-list">
              <section v-for="group in groupedResults" :key="group.runId" class="result-run">
                <h3>Run {{ group.runId }}</h3>
                <article
                  v-for="result in group.results"
                  :key="`${result.run_id}-${result.iteration}`"
                  class="result-card"
                >
                  <div class="result-card-header">
                    <strong>Iteration {{ result.iteration }}</strong>
                    <span class="status">{{ result.status }}</span>
                    <span class="duration">{{ formatDuration(result) }}</span>
                  </div>
                  <p>{{ result.result }}</p>
                </article>
              </section>
            </div>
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
select,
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
select:focus,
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

.filter-bar {
  display: grid;
  grid-template-columns: repeat(5, minmax(110px, 1fr)) auto;
  gap: 10px;
  align-items: end;
  margin: 14px 0 16px;
}

.filter-bar > div {
  min-width: 0;
}

.filter-bar label {
  display: block;
  margin-bottom: 6px;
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

.ghost-link {
  display: inline-flex;
  min-height: 38px;
  align-items: center;
  justify-content: center;
  border: 1px solid #cfd8df;
  border-radius: 6px;
  padding: 0 14px;
  color: #24313a;
  font-weight: 800;
  text-decoration: none;
  background: #ffffff;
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
  width: min(1180px, 100%);
  margin: 0 auto 16px;
  border: 1px solid #f0c5c5;
  border-radius: 8px;
  padding: 12px 14px;
  color: #7f1d1d;
  background: #fff5f5;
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

.detail-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 12px 0 16px;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(110px, 1fr));
  gap: 10px;
  margin: 0 0 16px;
}

.stats-grid > div {
  border: 1px solid #edf0ec;
  border-radius: 6px;
  padding: 10px;
  background: #fbfcfd;
}

.stats-grid dt {
  color: #5e6c75;
  font-size: 0.78rem;
  font-weight: 800;
}

.stats-grid dd {
  margin: 4px 0 0;
  color: #172026;
  font-size: 1.1rem;
  font-weight: 900;
}

.result-list {
  display: grid;
  gap: 12px;
}

.result-run {
  display: grid;
  gap: 10px;
}

.result-run h3 {
  margin: 0;
  color: #3f4b53;
  font-size: 0.92rem;
  letter-spacing: 0;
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

  .filter-bar,
  .stats-grid {
    grid-template-columns: 1fr;
  }
}
</style>
