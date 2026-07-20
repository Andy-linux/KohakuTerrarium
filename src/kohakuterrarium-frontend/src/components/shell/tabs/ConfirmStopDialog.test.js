import { flushPromises, mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { ElMessage } from "element-plus"

const testDoubles = vi.hoisted(() => ({
  apiClient: {
    delete: vi.fn(),
    interceptors: {
      request: { use: vi.fn() },
      response: { use: vi.fn() },
    },
  },
  instances: {
    stop: vi.fn(),
  },
  tabs: {
    detach: vi.fn(),
  },
}))

vi.mock("axios", () => ({
  default: {
    create: vi.fn(() => testDoubles.apiClient),
  },
}))

vi.mock("@/stores/instances", () => ({
  useInstancesStore: () => testDoubles.instances,
}))

vi.mock("@/stores/tabs", () => ({
  useTabsStore: () => testDoubles.tabs,
}))

vi.mock("@/components/common/ModalShell.vue", () => ({
  default: {
    name: "ModalShell",
    template: `<div><slot name="title" /><slot /><slot name="footer" /></div>`,
  },
}))

vi.mock("@/utils/i18n", () => ({
  useI18n: () => ({
    t(key, params = {}) {
      if (key === "home.stoppedMessage") return `Stopped ${params.name}`
      if (key === "home.stopFailedMessage") return `Failed to stop: ${params.message}`
      return key
    },
  }),
}))

import ConfirmStopDialog from "./ConfirmStopDialog.vue"
import { sessionAPI } from "@/utils/api"

const instance = {
  id: "graph/root session",
  config_name: "research-team",
  type: "terrarium",
}

function mountDialog() {
  return mount(ConfirmStopDialog, {
    props: { instance },
  })
}

function stopButton(wrapper) {
  return wrapper.findAll("button").find((button) => button.text().includes("Stop"))
}

beforeEach(() => {
  testDoubles.apiClient.delete.mockReset()
  testDoubles.instances.stop.mockReset()
  testDoubles.tabs.detach.mockReset().mockResolvedValue(undefined)
  vi.spyOn(ElMessage, "success").mockImplementation(() => {})
  vi.spyOn(ElMessage, "error").mockImplementation(() => {})
  vi.spyOn(console, "error").mockImplementation(() => {})
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe("sessionAPI.stopActive", () => {
  it("returns the backend stop response", async () => {
    const response = { status: "stopped" }
    testDoubles.apiClient.delete.mockResolvedValueOnce({ data: response })

    await expect(sessionAPI.stopActive(instance.id)).resolves.toEqual(response)
    expect(testDoubles.apiClient.delete).toHaveBeenCalledWith(
      "/sessions/active/graph%2Froot%20session",
    )
  })
})

describe("ConfirmStopDialog", () => {
  it("shows stopped feedback, detaches the surface, and emits stopped after success", async () => {
    testDoubles.instances.stop.mockResolvedValueOnce({ status: "stopped" })
    const wrapper = mountDialog()

    await stopButton(wrapper).trigger("click")
    await flushPromises()

    expect(ElMessage.success).toHaveBeenCalledWith("Stopped research-team")
    expect(testDoubles.tabs.detach).toHaveBeenCalledWith(instance.id)
    expect(wrapper.emitted("stopped")).toHaveLength(1)
    expect(ElMessage.error).not.toHaveBeenCalled()
  })

  it("shows backend detail and remains retryable when stopping fails", async () => {
    testDoubles.instances.stop
      .mockRejectedValueOnce({
        response: { data: { detail: "root is still shutting down" } },
      })
      .mockResolvedValueOnce({ status: "stopped" })
    const wrapper = mountDialog()

    await stopButton(wrapper).trigger("click")
    await flushPromises()

    expect(ElMessage.error).toHaveBeenCalledWith("Failed to stop: root is still shutting down")
    expect(testDoubles.tabs.detach).not.toHaveBeenCalled()
    expect(wrapper.emitted("stopped")).toBeUndefined()
    expect(wrapper.emitted("close")).toBeUndefined()
    expect(stopButton(wrapper).attributes("disabled")).toBeUndefined()

    await stopButton(wrapper).trigger("click")
    await flushPromises()

    expect(testDoubles.instances.stop).toHaveBeenCalledTimes(2)
    expect(testDoubles.tabs.detach).toHaveBeenCalledWith(instance.id)
    expect(wrapper.emitted("stopped")).toHaveLength(1)
  })

  it("shows a generic error when the backend provides no detail", async () => {
    testDoubles.instances.stop.mockRejectedValueOnce({})
    const wrapper = mountDialog()

    await stopButton(wrapper).trigger("click")
    await flushPromises()

    expect(ElMessage.error).toHaveBeenCalledWith("Failed to stop: Unknown error")
    expect(testDoubles.tabs.detach).not.toHaveBeenCalled()
    expect(wrapper.emitted("stopped")).toBeUndefined()
    expect(stopButton(wrapper).attributes("disabled")).toBeUndefined()
  })
})
