import { flushPromises, mount, shallowMount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import ElementPlus, { ElMessage } from "element-plus"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/utils/api", () => ({
  configAPI: {
    getModels: vi.fn(),
  },
  settingsAPI: {
    getKeys: vi.fn(),
    getBackends: vi.fn(),
    getNativeTools: vi.fn(),
    listMCP: vi.fn(),
    setDefaultModel: vi.fn(),
  },
}))

import PresetEditor from "./PresetEditor.vue"
import SettingsPage from "./SettingsPage.vue"
import { configAPI, settingsAPI } from "@/utils/api"

const builtinPreset = {
  name: "gpt-5.6-terra",
  model: "gpt-5.6-terra",
  provider: "codex",
  source: "preset",
  is_default: false,
  variation_groups: {},
}

function installBrowserShims() {
  const storage = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (key) => (storage.has(key) ? storage.get(key) : null),
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
    clear: () => storage.clear(),
  })
  vi.stubGlobal("matchMedia", (query) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }))
}

function mountPresetEditor(preset) {
  return mount(PresetEditor, {
    props: {
      preset,
      backends: [],
      mode: "view",
    },
    global: {
      plugins: [ElementPlus],
    },
  })
}

async function mountSettingsPage(models) {
  configAPI.getModels.mockResolvedValueOnce(models)
  const wrapper = shallowMount(SettingsPage, {
    global: {
      plugins: [ElementPlus],
    },
  })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  installBrowserShims()
  setActivePinia(createPinia())

  settingsAPI.getKeys.mockReset().mockResolvedValue({ providers: [] })
  settingsAPI.getBackends.mockReset().mockResolvedValue([])
  settingsAPI.getNativeTools.mockReset().mockResolvedValue([])
  settingsAPI.listMCP.mockReset().mockResolvedValue([])
  settingsAPI.setDefaultModel.mockReset().mockResolvedValue({ status: "ok" })
  configAPI.getModels.mockReset()

  vi.spyOn(ElMessage, "success").mockImplementation(() => {})
  vi.spyOn(ElMessage, "error").mockImplementation(() => {})
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe("PresetEditor default-model controls", () => {
  it("allows a built-in preset in view mode to be set as default", async () => {
    const wrapper = mountPresetEditor(builtinPreset)
    const setDefaultButton = wrapper
      .findAll("button")
      .find((button) => button.text().trim() === "Set as default")

    expect(setDefaultButton).toBeTruthy()
    await setDefaultButton.trigger("click")
    expect(wrapper.emitted("set-default")).toEqual([[builtinPreset]])
  })

  it("shows the current default state for a built-in preset in view mode", () => {
    const wrapper = mountPresetEditor({ ...builtinPreset, is_default: true })

    expect(wrapper.text()).toContain("default")
    expect(
      wrapper.findAll("button").some((button) => button.text().trim() === "Set as default"),
    ).toBe(false)
  })
})

describe("SettingsPage default-model request and refresh", () => {
  it("submits a provider-qualified selector", async () => {
    const wrapper = await mountSettingsPage([builtinPreset])
    wrapper.vm.selectPreset(builtinPreset)

    configAPI.getModels.mockResolvedValueOnce([{ ...builtinPreset, is_default: true }])
    await wrapper.vm.handleSetDefault(builtinPreset)

    expect(settingsAPI.setDefaultModel).toHaveBeenCalledWith("codex/gpt-5.6-terra")
  })

  it("refreshes from allPresets without reporting a second failure", async () => {
    const wrapper = await mountSettingsPage([builtinPreset])
    wrapper.vm.selectPreset(builtinPreset)
    const refreshedPreset = { ...builtinPreset, is_default: true }
    configAPI.getModels.mockResolvedValueOnce([refreshedPreset])

    await wrapper.vm.handleSetDefault(builtinPreset)
    await flushPromises()

    expect(wrapper.vm.editorPreset).toEqual(refreshedPreset)
    expect(ElMessage.success).toHaveBeenCalledTimes(1)
    expect(ElMessage.error).not.toHaveBeenCalled()
  })
})
