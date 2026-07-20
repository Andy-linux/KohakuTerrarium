import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useChatStore } from "./chat.js"

const apiMocks = vi.hoisted(() => ({
  getHistory: vi.fn(),
  regenerate: vi.fn(),
  editMessage: vi.fn(),
}))

vi.mock("@/utils/api", () => ({
  terrariumAPI: {
    getHistory: apiMocks.getHistory,
  },
  agentAPI: {
    regenerate: apiMocks.regenerate,
    editMessage: apiMocks.editMessage,
  },
}))

function prepareBranchStore() {
  const chat = useChatStore()
  chat._instanceId = "session-1"
  chat._instanceGraphId = "graph-1"
  chat.activeTab = "main"
  chat.tabs = ["main"]
  chat.messagesByTab = {
    main: [
      {
        id: "user-1",
        role: "user",
        content: "original",
        turnIndex: 1,
        latestBranch: 1,
      },
      { id: "assistant-1", role: "assistant", content: "old answer", turnIndex: 1 },
    ],
  }
  chat.eventsByTab = {
    main: [
      {
        type: "user_message",
        content: "original",
        event_id: 1,
        turn_index: 1,
        branch_id: 1,
      },
    ],
  }
  chat.branchViewByTab = { main: { 1: 1 } }
  chat.processingByTab = { main: false }
  return chat
}

function completedBranchHistory({ content = "original", pendingJob = false } = {}) {
  const events = [
    {
      type: "processing_start",
      event_id: 10,
      turn_index: 1,
      branch_id: 2,
    },
    {
      type: "user_message",
      content,
      event_id: 11,
      turn_index: 1,
      branch_id: 2,
    },
    {
      type: "text_chunk",
      content: "new answer",
      event_id: 12,
      turn_index: 1,
      branch_id: 2,
    },
  ]
  if (pendingJob) {
    events.push({
      type: "tool_call",
      name: "bash",
      call_id: "job-pending",
      args: { command: "sleep 10" },
      event_id: 13,
      turn_index: 1,
      branch_id: 2,
    })
  } else {
    events.push({
      type: "processing_end",
      event_id: 13,
      turn_index: 1,
      branch_id: 2,
    })
  }
  return { events, messages: [], is_processing: false }
}

describe("chat branch operation state", () => {
  beforeEach(() => {
    vi.useRealTimers()
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it("reconciles a predicted branch collision from processing_start atomically", () => {
    const chat = useChatStore()
    chat.activeTab = "main"
    chat.tabs = ["main"]
    chat.messagesByTab = { main: [] }
    chat.eventsByTab = {
      main: [
        {
          type: "processing_start",
          turn_index: 1,
          branch_id: 2,
          _optimistic: true,
        },
      ],
    }
    chat.branchViewByTab = { main: { 1: 2 } }
    chat._streamingBranchByTab = { main: { turnIndex: 1, branchId: 2 } }
    chat._branchResyncPendingByTab = {
      main: { active: true, expectedBranchByTurn: { 1: 2 } },
    }
    chat.branchOperationByTab.main = {
      type: "edit",
      phase: "starting",
      turnIndex: 1,
      predictedBranch: 2,
      requestId: "request-1",
    }

    chat._onMessage({
      type: "processing_start",
      source: "main",
      turn_index: 1,
      branch_id: 3,
    })

    expect(chat.branchViewByTab.main).toEqual({ 1: 3 })
    expect(chat._streamingBranchByTab.main).toEqual({ turnIndex: 1, branchId: 3 })
    expect(chat._branchResyncPendingByTab.main.expectedBranchByTurn).toEqual({ 1: 3 })
    expect(chat.eventsByTab.main[0]).toMatchObject({ turn_index: 1, branch_id: 3 })
    expect(chat.branchOperationByTab.main).toMatchObject({ phase: "accepted", branchId: 3 })
  })

  it("ignores processing_start from another request id", () => {
    const chat = useChatStore()
    chat._instanceGeneration = 2
    chat.activeTab = "main"
    chat.tabs = ["main"]
    chat.messagesByTab = { main: [] }
    chat.branchOperationByTab.main = {
      type: "edit",
      phase: "starting",
      turnIndex: 1,
      predictedBranch: 2,
      requestId: "request-1",
      instanceGeneration: 2,
    }

    chat._onMessage({
      type: "processing_start",
      source: "main",
      turn_index: 1,
      branch_id: 3,
      request_id: "request-2",
    })

    expect(chat.branchOperationByTab.main).toMatchObject({
      phase: "starting",
      requestId: "request-1",
    })
  })

  it("clears branch operations on idle, reset, and connection errors", () => {
    const chat = useChatStore()
    chat.activeTab = "main"
    chat.tabs = ["main"]
    chat.messagesByTab = { main: [] }
    chat.branchOperationByTab.main = { type: "edit", phase: "accepted" }

    chat._onMessage({ type: "idle", source: "main" })
    expect(chat.branchOperationByTab.main).toBeNull()

    chat.branchOperationByTab.main = { type: "edit", phase: "starting" }
    chat._onMessage({ type: "error", source: "main", content: "failed" })
    expect(chat.branchOperationByTab.main).toBeNull()
    expect(chat.branchOperationErrorByTab.main).toBe("failed")

    chat.branchOperationByTab.main = { type: "edit", phase: "starting" }
    chat.resetForRouteSwitch()
    expect(chat.branchOperationByTab).toEqual({})
  })

  it("keeps operations independent across creature tabs", () => {
    const chat = useChatStore()
    chat._setBranchOperation("alpha", { type: "edit", phase: "starting" })
    chat._setBranchOperation("beta", { type: "regenerate", phase: "starting" })

    expect(chat.branchOperationByTab.alpha.type).toBe("edit")
    expect(chat.branchOperationByTab.beta.type).toBe("regenerate")

    chat._failBranchOperation("alpha", new Error("collision"))
    expect(chat.branchOperationByTab.alpha).toBeNull()
    expect(chat.branchOperationErrorByTab.alpha).toBe("collision")
    expect(chat.branchOperationByTab.beta.type).toBe("regenerate")
  })

  it("unlocks regenerate when HTTP and canonical history finish without a WS terminal", async () => {
    const chat = prepareBranchStore()
    apiMocks.regenerate.mockResolvedValue({
      status: "completed",
      turn_index: 1,
      branch_id: 2,
    })
    apiMocks.getHistory.mockResolvedValue(completedBranchHistory())

    const result = await chat.regenerateLastResponse({ turnIndex: 1 })

    expect(result.ok).toBe(true)
    expect(chat.branchOperationByTab.main).toBeNull()
    expect(chat.processingByTab.main).toBe(false)
    expect(chat._streamingBranchByTab.main).toBeUndefined()
  })

  it("unlocks edit and rerun when HTTP and canonical history finish without a WS terminal", async () => {
    const chat = prepareBranchStore()
    apiMocks.editMessage.mockResolvedValue({
      status: "completed",
      turn_index: 1,
      branch_id: 2,
    })
    apiMocks.getHistory.mockResolvedValue(completedBranchHistory({ content: "edited" }))

    const result = await chat.editMessage(0, "edited", {
      turnIndex: 1,
      latestBranch: 1,
      userPosition: 0,
    })

    expect(result.ok).toBe(true)
    expect(chat.branchOperationByTab.main).toBeNull()
    expect(chat.processingByTab.main).toBe(false)
    expect(chat._streamingBranchByTab.main).toBeUndefined()
  })

  it("unlocks when transport times out but canonical history confirms the edit", async () => {
    const chat = prepareBranchStore()
    apiMocks.editMessage.mockRejectedValue(
      Object.assign(new Error("timeout of 30000ms exceeded"), {
        code: "ECONNABORTED",
      }),
    )
    apiMocks.getHistory.mockResolvedValue(completedBranchHistory({ content: "edited" }))

    const result = await chat.editMessage(0, "edited", {
      turnIndex: 1,
      latestBranch: 1,
      userPosition: 0,
    })

    expect(result.ok).toBe(true)
    expect(chat.branchOperationByTab.main).toMatchObject({
      transportUncertain: true,
    })

    await chat._resyncHistory("main")

    expect(chat.branchOperationByTab.main).toBeNull()
    expect(chat.processingByTab.main).toBe(false)
    expect(chat._branchResyncPendingByTab.main).toBeUndefined()
    chat._clearBranchResyncTimers()
  })

  it("keeps processing active when canonical branch history still has a pending job", async () => {
    const chat = prepareBranchStore()
    apiMocks.regenerate.mockResolvedValue({
      status: "completed",
      turn_index: 1,
      branch_id: 2,
    })
    apiMocks.getHistory.mockResolvedValue(completedBranchHistory({ pendingJob: true }))

    const result = await chat.regenerateLastResponse({ turnIndex: 1 })

    expect(result.ok).toBe(true)
    expect(chat.branchOperationByTab.main).toBeNull()
    expect(chat.processingByTab.main).toBe(true)
  })

  it("releases a stale branch-operation lock with a visible error", () => {
    const chat = prepareBranchStore()
    chat.processingByTab.main = true
    chat.branchOperationByTab.main = { type: "edit", phase: "accepted" }
    chat.branchViewByTab.main = { 1: 2 }
    const pending = { active: true, expectedBranchByTurn: { 1: 2 } }
    chat._branchResyncPendingByTab.main = pending

    chat._dropStaleBranchOp("main", pending)

    expect(chat.branchOperationByTab.main).toBeNull()
    expect(chat.branchOperationErrorByTab.main).toMatch(/did not appear/i)
    expect(chat.processingByTab.main).toBe(false)
  })

  it("performs the final canonical resync before declaring the branch stale", async () => {
    vi.useFakeTimers()
    const chat = prepareBranchStore()
    chat.processingByTab.main = true
    chat.branchOperationByTab.main = {
      type: "regenerate",
      phase: "accepted",
      httpCompleted: true,
    }
    chat.branchViewByTab.main = { 1: 2 }
    chat._branchResyncPendingByTab.main = {
      active: true,
      retries: 40,
      expectedBranchByTurn: { 1: 2 },
    }
    apiMocks.getHistory.mockResolvedValue(completedBranchHistory())

    chat._scheduleBranchResync("main")
    await vi.advanceTimersByTimeAsync(500)

    expect(apiMocks.getHistory).toHaveBeenCalledOnce()
    expect(chat.branchOperationByTab.main).toBeNull()
    expect(chat.branchOperationErrorByTab.main).toBeFalsy()
    expect(chat.processingByTab.main).toBe(false)
  })

  it("declares the branch stale only after the final resync remains incomplete", async () => {
    vi.useFakeTimers()
    const chat = prepareBranchStore()
    chat.processingByTab.main = true
    chat.branchOperationByTab.main = {
      type: "regenerate",
      phase: "accepted",
      httpCompleted: true,
    }
    chat.branchViewByTab.main = { 1: 2 }
    chat._branchResyncPendingByTab.main = {
      active: true,
      retries: 40,
      expectedBranchByTurn: { 1: 2 },
    }
    apiMocks.getHistory.mockResolvedValue({
      events: chat.eventsByTab.main,
      messages: [],
      is_processing: false,
    })

    chat._scheduleBranchResync("main")
    await vi.advanceTimersByTimeAsync(500)

    expect(apiMocks.getHistory).toHaveBeenCalledOnce()
    expect(chat.branchOperationByTab.main).toBeNull()
    expect(chat.branchOperationErrorByTab.main).toMatch(/did not appear/i)
    expect(chat.processingByTab.main).toBe(false)
    expect(vi.getTimerCount()).toBe(0)
  })
})
