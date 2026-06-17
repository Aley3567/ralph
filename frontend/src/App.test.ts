import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App.vue";

type LoopConfig = {
  id: string;
  name: string;
  prompt: string;
  max_iterations: number;
  termination_condition: string | null;
  working_directory: string;
  status: string;
  current_iteration: number;
  template_id: string | null;
  created_at: string;
  updated_at: string;
};

type Template = {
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

const baseConfig = (overrides: Partial<LoopConfig> = {}): LoopConfig => ({
  id: "config-1",
  name: "Code review loop",
  prompt: "Run tests and summarize failures.",
  max_iterations: 3,
  termination_condition: null,
  working_directory: "/tmp/project",
  status: "pending",
  current_iteration: 0,
  template_id: null,
  created_at: "2026-06-18T00:00:00Z",
  updated_at: "2026-06-18T00:00:00Z",
  ...overrides,
});

const baseTemplate = (overrides: Partial<Template> = {}): Template => ({
  id: "template-1",
  name: "Code Quality Check",
  description: "Run linting, tests, and security checks.",
  prompt: "Run lint, tests, and security checks.",
  max_iterations: 3,
  termination_condition: null,
  working_directory: "/tmp/project",
  is_template: true,
  is_preset: true,
  created_at: "2026-06-18T00:00:00Z",
  updated_at: "2026-06-18T00:00:00Z",
  ...overrides,
});

function response(body: unknown, status = 200) {
  return Promise.resolve(
    new Response(body === null ? null : JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
}

function installFetch(configs: LoopConfig[], templates: Template[] = [baseTemplate()]) {
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";

    if (url === "/api/configs" && method === "GET") {
      return response(configs);
    }

    if (url === "/api/configs" && method === "POST") {
      const payload = JSON.parse(String(init?.body));
      const created = baseConfig({
        ...payload,
        id: "config-new",
        status: "pending",
        current_iteration: 0,
        template_id: null,
      });
      configs.push(created);
      return response(created, 201);
    }

    if (url === "/api/templates" && method === "GET") {
      return response(templates);
    }

    if (url === "/api/configs/from-template/template-1" && method === "POST") {
      const created = baseConfig({
        id: "config-from-template",
        name: templates[0].name,
        prompt: templates[0].prompt,
        max_iterations: templates[0].max_iterations,
        termination_condition: templates[0].termination_condition,
        working_directory: templates[0].working_directory,
        template_id: templates[0].id,
      });
      configs.push(created);
      return response(created, 201);
    }

    if (url === "/api/templates/template-1/clone" && method === "POST") {
      const clone = baseTemplate({
        id: "template-copy",
        name: "Code Quality Check (Copy)",
        is_preset: false,
      });
      templates.push(clone);
      return response(clone, 201);
    }

    if (url === "/api/templates/user-template" && method === "DELETE") {
      const index = templates.findIndex((template) => template.id === "user-template");
      templates.splice(index, 1);
      return response(null, 204);
    }

    if (url === "/api/configs/config-1" && method === "PUT") {
      const payload = JSON.parse(String(init?.body));
      const updated = { ...configs[0], ...payload, updated_at: "2026-06-18T01:00:00Z" };
      configs[0] = updated;
      return response(updated);
    }

    if (url === "/api/configs/config-1" && method === "DELETE") {
      configs.splice(0, 1);
      return response(null, 204);
    }

    return response({ detail: "Not found" }, 404);
  });

  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("App", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
  });

  it("loads configured loops on the dashboard", async () => {
    installFetch([baseConfig({ current_iteration: 1 })]);

    const wrapper = mount(App);
    await flushPromises();

    expect(wrapper.text()).toContain("Code review loop");
    expect(wrapper.text()).toContain("pending");
    expect(wrapper.text()).toContain("1 / 3");
    expect(wrapper.text()).toContain("/tmp/project");
  });

  it("submits the config editor and refreshes the dashboard", async () => {
    const fetchMock = installFetch([]);
    const wrapper = mount(App);
    await flushPromises();

    await wrapper.get("#config-name").setValue("Release loop");
    await wrapper.get("#config-prompt").setValue("Run build and summarize failures.");
    await wrapper.get("#config-max-iterations").setValue(4);
    await wrapper.get("#config-termination-condition").setValue("Stop after a green build.");
    await wrapper.get("#config-working-directory").setValue("/tmp/release");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/configs",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          name: "Release loop",
          prompt: "Run build and summarize failures.",
          max_iterations: 4,
          termination_condition: "Stop after a green build.",
          working_directory: "/tmp/release",
        }),
      }),
    );
    expect(wrapper.text()).toContain("Release loop");
    expect(wrapper.text()).toContain("0 / 4");
  });

  it("edits an existing config with the same form", async () => {
    const fetchMock = installFetch([baseConfig()]);
    const wrapper = mount(App);
    await flushPromises();

    await wrapper.get('[data-test="edit-config-1"]').trigger("click");
    await wrapper.get("#config-name").setValue("Updated loop");
    await wrapper.get("#config-max-iterations").setValue(5);
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/configs/config-1",
      expect.objectContaining({
        method: "PUT",
        body: JSON.stringify({
          name: "Updated loop",
          prompt: "Run tests and summarize failures.",
          max_iterations: 5,
          termination_condition: null,
          working_directory: "/tmp/project",
        }),
      }),
    );
    expect(wrapper.text()).toContain("Updated loop");
    expect(wrapper.text()).toContain("0 / 5");
  });

  it("deletes a config from the dashboard", async () => {
    const fetchMock = installFetch([baseConfig()]);
    const wrapper = mount(App);
    await flushPromises();

    await wrapper.get('[data-test="delete-config-1"]').trigger("click");
    await flushPromises();

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/configs/config-1",
      expect.objectContaining({ method: "DELETE" }),
    );
    expect(wrapper.text()).not.toContain("Code review loop");
    expect(wrapper.text()).toContain("No loop configs yet.");
  });

  it("lists templates and supports use, clone, and delete actions", async () => {
    const templates = [
      baseTemplate(),
      baseTemplate({
        id: "user-template",
        name: "Custom review",
        description: "Team-specific checks.",
        is_preset: false,
      }),
    ];
    const fetchMock = installFetch([], templates);
    const wrapper = mount(App);
    await flushPromises();

    expect(wrapper.text()).toContain("Code Quality Check");
    expect(wrapper.text()).toContain("Run linting, tests, and security checks.");
    expect(wrapper.text()).toContain("Preset");
    expect(wrapper.text()).toContain("Custom review");

    await wrapper.get('[data-test="use-template-1"]').trigger("click");
    await flushPromises();

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/configs/from-template/template-1",
      expect.objectContaining({ method: "POST" }),
    );
    expect(wrapper.text()).toContain("0 / 3");

    await wrapper.get('[data-test="clone-template-1"]').trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("Code Quality Check (Copy)");

    await wrapper.get('[data-test="delete-user-template"]').trigger("click");
    await flushPromises();

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/templates/user-template",
      expect.objectContaining({ method: "DELETE" }),
    );
    expect(wrapper.text()).not.toContain("Custom review");
  });
});
