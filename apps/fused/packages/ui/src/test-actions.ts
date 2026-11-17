import type { TaskChatMessage as ChatMessage } from "@/lib/taskChatMessageTypes.js";
import { shouldExposeE2EStoreBridge } from "@/lib/e2eStoreBridge.js";
import type { IBotsService, IKnowLensAgentService, IKnowLensTaskService } from "@knowlens/services";
import type { TaskListE2EActions } from "@/lib/taskListE2EActions.js";
import { useEffect } from "react";
import type { Locale } from "@knowlens/shared";

// Vite 注入的 import.meta.env 类型声明
declare global {
  interface ImportMeta {
    env: { PROD: boolean; DEV: boolean; [key: string]: unknown };
  }
}

/**
 * E2E 测试可通过 window.__testActions 调用的操作集合。
 * 仅在非 production 环境下注册，避免泄露到生产。
 */
export interface TestActions extends TaskListE2EActions {
  /** 受控 E2E 输入走真实 Host Bot 服务与 CLI admission，不伪造队列投影。 */
  sendBotMessage: IBotsService["handleInboundMessage"];
  /** 受控材料夹具走真实任务服务、上传与 CLI 队列，不注入 UI row。 */
  submitBotGroupInput: NonNullable<IKnowLensTaskService["submitBotGroupInput"]>;
  /** 获取当前主题 */
  getTheme: () => string;
  /** 设置主题 */
  setTheme: (theme: "light" | "dark" | "zai-light" | "zai-dark" | "system") => void;
  /** 获取当前语言，仅供跨语言展示 E2E */
  getLocale: () => Locale;
  /** 设置当前语言，仅供跨语言展示 E2E */
  setLocale: (locale: Locale) => void;
  /** 注入聊天展示用的 mock 消息 */
  setChatMessages: (messages: ChatMessage[]) => void;
  /** 获取当前 mock 消息数量 */
  getChatMessageCount: () => number;
  /** E2E 通过真实 knowlensAgentService 拉取插件 overview */
  getPluginsOverview: IKnowLensAgentService["getPluginsOverview"];
  /** E2E 通过真实 knowlensAgentService 添加 marketplace */
  addPluginMarketplace: IKnowLensAgentService["addPluginMarketplace"];
  /** E2E 通过真实 knowlensAgentService 刷新 marketplace */
  updatePluginMarketplace: IKnowLensAgentService["updatePluginMarketplace"];
  /** E2E 通过真实 knowlensAgentService 安装 marketplace plugin */
  installPlugin: IKnowLensAgentService["installPlugin"];
  /** E2E 通过真实 knowlensAgentService 触发插件 discover */
  listPlugins: IKnowLensAgentService["listPlugins"];
  /** E2E 通过真实 knowlensAgentService 查询 Workspace/Session Plugin catalog */
  getPluginReferenceCatalog: IKnowLensAgentService["getPluginReferenceCatalog"];
}

declare global {
  interface Window {
    __testActions?: TestActions;
  }
}

/**
 * 将 test actions 注册到 window.__testActions。
 * 仅在 import.meta.env.PROD 为 true 时跳过注册（Vite 环境）。
 */
export function useTestActions(actions: TestActions) {
  useEffect(() => {
    // E2E 的 production renderer 也需要服务入口；只能由专用 bridge 开关打开，避免普通生产包泄露。
    if (import.meta.env.PROD && !shouldExposeE2EStoreBridge()) return;
    window.__testActions = actions;
    return () => {
      actions.releaseTaskMembershipRefreshHold();
      delete window.__testActions;
    };
  }, [actions]);
}
