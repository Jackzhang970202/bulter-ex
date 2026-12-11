import { recordArmsCustomEventForE2E } from "@knowlens/ui";
import {
  DesktopCommandIds,
  buildLocalMediaPreviewUrl,
  resolveLocaleFromLanguageTag,
  unwrapRemoteWorkspaceBindResult,
  type IPlatformService,
} from "@knowlens/shared";

import { desktopBrowserPlatformBridge } from "./desktopBrowserPlatformBridge.js";
import { registerAppControlNavigationHandler } from "#src/app-control-navigation/renderer.js";
import { createDesktopPluginSandboxPlatform } from "./plugin-sandbox/desktopPluginSandboxPlatform.js";

export function createDesktopPlatform(options: {
  isLocalDevelopmentRuntime: boolean;
}): IPlatformService {
  return {
    onAppControlNavigation: (handler) =>
      registerAppControlNavigationHandler(
        {
          subscribe: (listener) => window.knowlens.onAppControlNavigationMessage(listener),
          register: (generation) =>
            window.knowlens.sendAppControlNavigation({ type: "register", generation }),
          unregister: (generation) =>
            window.knowlens.sendAppControlNavigation({ type: "unregister", generation }),
          reply: (message) => window.knowlens.sendAppControlNavigation({ type: "result", ...message }),
        },
        handler,
        crypto.randomUUID(),
      ),
    canSelectFilePath: true,
    canOpenLocalFiles: true,
    pluginSandbox: createDesktopPluginSandboxPlatform(),
    createLocalMediaPreviewUrl: buildLocalMediaPreviewUrl,
    isLocalDevelopmentRuntime: options.isLocalDevelopmentRuntime,
    knowLensDataSources: window.knowlens.knowLensDataSources
      ? {
          list: () => window.knowlens.knowLensDataSources!.list(),
          create: (input) => window.knowlens.knowLensDataSources!.create(input),
          update: (id, input) => window.knowlens.knowLensDataSources!.update(id, input),
          remove: (id) => window.knowlens.knowLensDataSources!.remove(id),
          test: (id) => window.knowlens.knowLensDataSources!.test(id),
          introspect: (id) => window.knowlens.knowLensDataSources!.introspect(id),
        }
      : undefined,
    selectDirectory: () => window.knowlens.selectDirectory(),
    selectDirectories: () => window.knowlens.selectDirectories(),
    selectFile: () => window.knowlens.selectFile(),
    selectFiles: () => window.knowlens.selectFiles?.() ?? Promise.resolve([]),
    createTempTextAttachment: (payload) => window.knowlens.createTempTextAttachment(payload),
    materializeWorkflowArtifactFile: (payload) =>
      window.knowlens.materializeWorkflowArtifactFile(payload),
    onRemoteConnectionLog: (handler) => window.knowlens.onRemoteConnectionLog(handler),
    onRemoteSessionClosed: (handler) => window.knowlens.onRemoteSessionClosed(handler),
    // Source 自动重连会替换 logical session；统一由 preload bridge 转发换代事件。
    onRemoteSessionReconnected: (handler) =>
      window.knowlens.onRemoteSessionReconnected?.(handler) ?? (() => {}),
    activateOrSetWorkspace: (path) =>
      window.knowlens.activateOrSetWorkspace?.(path) ?? Promise.resolve({ activated: false }),
    connectRemote: (remoteOptions, requestId, context) =>
      window.knowlens.connectRemote(remoteOptions, requestId, context),
    requestSourceSettingsAttachment: (sourceServerId) =>
      window.knowlens.requestSourceSettingsAttachment?.(sourceServerId) ??
      Promise.reject(new Error("Source settings attachment bridge unavailable")),
    cancelPendingRemoteConnection: (requestId) =>
      window.knowlens.cancelPendingRemoteConnection?.(requestId) ?? Promise.resolve(),
    bindRemoteWorkspaceSessionContext: async (context) => {
      if (!window.knowlens.bindRemoteWorkspaceSessionContext) {
        throw new Error("Desktop bindRemoteWorkspaceSessionContext bridge unavailable");
      }
      // preload 返回结构化结果，在页面一侧还原错误才能保留 code/retryable。
      return unwrapRemoteWorkspaceBindResult(
        await window.knowlens.bindRemoteWorkspaceSessionContext(context),
      );
    },
    startWebRemoteControl: (context) => window.knowlens.startWebRemoteControl(context),
    stopWebRemoteControl: () => window.knowlens.stopWebRemoteControl(),
    getWebRemoteControlStatus: () => window.knowlens.getWebRemoteControlStatus(),
    onWebRemoteControlStatusChanged: (handler) =>
      window.knowlens.onWebRemoteControlStatusChanged?.(handler) ?? (() => {}),
    disposeRemoteSession: (sessionId) => window.knowlens.disposeRemoteSession(sessionId),
    isDockerAvailable: () => window.knowlens.isDockerAvailable(),
    listWSLDistros: () => window.knowlens.listWSLDistros(),
    listDockerContainers: () => window.knowlens.listDockerContainers(),
    listSSHConfigAliases: () => window.knowlens.listSSHConfigAliases(),
    loadMcpFromUserDirectory: (payload) => window.knowlens.loadMcpFromUserDirectory(payload),
    saveMcpToUserDirectory: (payload) => window.knowlens.saveMcpToUserDirectory(payload),
    migrateLegacyCommonMcp: (payload) => window.knowlens.migrateLegacyCommonMcp(payload),
    openExternal: (url) => window.knowlens.openExternal(url),
    openFeedback: () => window.knowlens.executeDesktopCommand(DesktopCommandIds.OpenFeedback),
    openCommunity: () => window.knowlens.executeDesktopCommand(DesktopCommandIds.OpenCommunity),
    canOpenCommunity: (locale) => window.knowlens.canOpenCommunity(locale),
    openInFileManager: (path) => window.knowlens.openInFileManager(path),
    openExternalFile: (path) => window.knowlens.openExternalFile(path),
    openCuaPermissionOnboarding: window.knowlens.openCuaPermissionOnboarding
      ? (permissionOptions) =>
          window.knowlens.openCuaPermissionOnboarding?.(permissionOptions) ??
          Promise.resolve({ success: false, error: "not_supported" })
      : undefined,
    prepareCuaHelperPermissionDrag: window.knowlens.prepareCuaHelperPermissionDrag
      ? () =>
          window.knowlens.prepareCuaHelperPermissionDrag?.() ??
          Promise.resolve({ success: false, error: "not_supported" })
      : undefined,
    startCuaHelperPermissionDrag: window.knowlens.startCuaHelperPermissionDrag
      ? () => window.knowlens.startCuaHelperPermissionDrag?.()
      : undefined,
    notifyWebRemoteControlAuthStateChanged: (change) =>
      window.knowlens.notifyWebRemoteControlAuthStateChanged(change),
    registerOAuthState: (payload) => window.knowlens.registerOAuthState(payload),
    onOAuthCallback: (callback) => window.knowlens.onOAuthCallback(callback),
    onPaymentCallback: (callback) => window.knowlens.onPaymentCallback(callback),
    onShareImport: (callback) => window.knowlens.onShareImport?.(callback) ?? (() => {}),
    notifyRendererReady: () => window.knowlens.notifyRendererReady(),
    syncTelemetryContext: (context) => window.knowlens.syncTelemetryContext(context),
    reportTelemetryEvent: (payload) => window.knowlens.reportTelemetryEvent(payload),
    reportArmsCustomEvent: (payload) => {
      recordArmsCustomEventForE2E(payload);
      return window.knowlens.reportArmsCustomEvent(payload);
    },
    getRendererActionTraceConfig: window.knowlens.getRendererActionTraceConfig
      ? () => window.knowlens.getRendererActionTraceConfig!()
      : undefined,
    onRendererActionTraceConfigChanged: window.knowlens.onRendererActionTraceConfigChanged
      ? (callback) => window.knowlens.onRendererActionTraceConfigChanged!(callback)
      : undefined,
    reportLocalTtftBatch: (batch) => window.knowlens.reportLocalTtftBatch(batch),
    reportRendererActionTraceBatch: window.knowlens.reportRendererActionTraceBatch
      ? (batch) => window.knowlens.reportRendererActionTraceBatch!(batch)
      : undefined,
    reportRendererHeapSample: window.knowlens.reportRendererHeapSample
      ? (sample) => window.knowlens.reportRendererHeapSample!(sample)
      : undefined,
    showTaskNotification: (payload) => window.knowlens.showTaskNotification(payload),
    // 扩展的系统通知（§18.1 H8）：只有桌面实现；Web 与手机远控没有这两个方法，Renderer 按 unsupported 处理。
    showExtensionNotification: (payload) => window.knowlens.showExtensionNotification(payload),
    onExtensionNotificationClick: (handler) => window.knowlens.onExtensionNotificationClick(handler),
    syncWindowTabs: (paths) => window.knowlens.syncWindowTabs(paths),
    syncWebRemoteControlWorkspaces: (workspaces) =>
      window.knowlens.syncWebRemoteControlWorkspaces?.(workspaces),
    onWebRemoteControlReconnectWorkspace: (handler) =>
      window.knowlens.onWebRemoteControlReconnectWorkspace?.(handler) ?? (() => {}),
    onWebRemoteControlRendererAction: (handler) =>
      window.knowlens.onWebRemoteControlRendererAction?.(handler) ?? (() => {}),
    syncWindowUnreadCount: (count) => window.knowlens.syncWindowUnreadCount(count),
    syncActiveTaskSession: (sessionId) => window.knowlens.syncActiveTaskSession(sessionId),
    syncAppSettings: (patch) => window.knowlens.syncAppSettings?.(patch),
    // 桥缺失（旧 preload 升级窗口）时按 supported 兜底，与 Windows 现状一致，设置开关可用。
    getCloseToTrayCapability: () =>
      window.knowlens.getCloseToTrayCapability?.() ??
      Promise.resolve({ supported: true, gnomeLikeWithoutTray: false }),
    setShortcutRecordingActive: (active) => window.knowlens.setShortcutRecordingActive?.(active),
    onFocusTab: (handler) => window.knowlens.onFocusTab(handler),
    onNewTab: (handler) => window.knowlens.onNewTab(handler),
    onCloseActiveContextRequest: (handler) =>
      window.knowlens.onCloseActiveContextRequest?.(handler) ?? (() => {}),
    onOpenBrowserUrl: (handler) => window.knowlens.onOpenBrowserUrl?.(handler) ?? (() => {}),
    onEmbeddedBrowserPermissionPrompt: (handler) =>
      window.knowlens.onEmbeddedBrowserPermissionPrompt?.(handler) ?? (() => {}),
    resolveEmbeddedBrowserPermissionPrompt: (request) =>
      window.knowlens.resolveEmbeddedBrowserPermissionPrompt?.(request),
    getEmbeddedBrowserSitePermissions: () =>
      window.knowlens.getEmbeddedBrowserSitePermissions?.() ?? Promise.resolve({}),
    setEmbeddedBrowserSitePermission: (request) =>
      window.knowlens.setEmbeddedBrowserSitePermission?.(request) ?? Promise.resolve({}),
    clearEmbeddedBrowserSitePermissions: () =>
      window.knowlens.clearEmbeddedBrowserSitePermissions?.() ?? Promise.resolve({}),
    resetEmbeddedBrowserSitePermission: (request) =>
      window.knowlens.resetEmbeddedBrowserSitePermission?.(request) ?? Promise.resolve({}),
    onBrowserViewScreenshotSurfacePrepare: (handler) =>
      window.knowlens.onBrowserViewScreenshotSurfacePrepare?.(handler) ?? (() => {}),
    onBrowserViewScreenshotSurfaceRelease: (handler) =>
      window.knowlens.onBrowserViewScreenshotSurfaceRelease?.(handler) ?? (() => {}),
    browserViewScreenshotSurfaceReady: (payload) =>
      window.knowlens.browserViewScreenshotSurfaceReady?.(payload),
    ...desktopBrowserPlatformBridge,
    onNewTask: (handler) => window.knowlens.onNewTask(handler),
    onOpenWorkspace: (handler) => {
      // 开发态或升级后的旧窗口可能仍运行未暴露 onOpenWorkspace 的 preload，
      // renderer 直接调用会在启动时崩溃。这里和 activateOrSetWorkspace 一样做兼容兜底，
      // 缺少该 bridge 时只禁用原生菜单回调，不影响应用继续打开。
      return window.knowlens.onOpenWorkspace?.(handler) ?? (() => {});
    },
    onOpenWorkspacePath: (handler) => window.knowlens.onOpenWorkspacePath?.(handler) ?? (() => {}),
    onOpenFeedbackDialog: (handler) => window.knowlens.onOpenFeedbackDialog?.(handler) ?? (() => {}),
    onOpenTicketsPanel: (handler) => window.knowlens.onOpenTicketsPanel?.(handler) ?? (() => {}),
    onWindowFullscreenChanged: (handler) => window.knowlens.onWindowFullscreenChanged(handler),
    getDesktopWindowChromeState: window.knowlens.getDesktopWindowChromeState
      ? () => window.knowlens.getDesktopWindowChromeState!()
      : undefined,
    onDesktopWindowChromeStateChanged: window.knowlens.onDesktopWindowChromeStateChanged
      ? (handler) => window.knowlens.onDesktopWindowChromeStateChanged!(handler)
      : undefined,
    getWindowControlsOverlayMetrics: () => window.knowlens.getWindowControlsOverlayMetrics?.() ?? null,
    onWindowControlsOverlayChanged: (handler) =>
      window.knowlens.onWindowControlsOverlayChanged?.(handler) ?? (() => {}),
    getDesktopZoomLevel: () =>
      window.knowlens.getDesktopZoomLevel?.() ?? Promise.resolve({ zoomLevel: 0 }),
    onDesktopZoomLevelChanged: (handler) =>
      window.knowlens.onDesktopZoomLevelChanged?.(handler) ?? (() => {}),
    onTaskNotificationClick: (handler) => window.knowlens.onTaskNotificationClick(handler),
    exportLogs: () => window.knowlens.exportLogs(),
    captureWindowScreenshot: () =>
      window.knowlens.captureWindowScreenshot?.() ?? Promise.resolve(null),
    onUpdateReady: (callback) => window.knowlens.onUpdateReady(callback),
    onUpdateCheckResult: (callback) => window.knowlens.onUpdateCheckResult(callback),
    onUpdateStateChanged: (callback) => window.knowlens.onUpdateStateChanged?.(callback) ?? (() => {}),
    getUpdateState: () =>
      window.knowlens.getUpdateState?.() ?? Promise.resolve({ kind: "idle", enabled: true }),
    downloadUpdate: () => window.knowlens.downloadUpdate?.() ?? Promise.resolve(),
    cancelUpdateDownload: () => window.knowlens.cancelUpdateDownload?.() ?? Promise.resolve(),
    openUpdateStatusWindow: () => window.knowlens.openUpdateStatusWindow?.() ?? Promise.resolve(),
    getAutoUpdatePreferences: () =>
      window.knowlens.getAutoUpdatePreferences?.() ??
      Promise.resolve({ autoDownloadAndInstallUpdates: false }),
    setAutoDownloadAndInstallUpdates: (enabled) =>
      window.knowlens.setAutoDownloadAndInstallUpdates?.(enabled) ?? Promise.resolve(),
    getDesktopSessionActivity: () =>
      window.knowlens.getDesktopSessionActivity?.() ??
      Promise.resolve({ runningAgentSessionCount: 0 }),
    getKnowLensStdioTapDevState: () =>
      window.knowlens.getKnowLensStdioTapDevState?.() ??
      Promise.resolve({ enabled: false, visible: false, logDir: "", statePath: "" }),
    onSettingsChanged: (callback) => window.knowlens.onSettingsChanged?.(callback) ?? (() => {}),
    onApplicationLocaleChanged: (callback) =>
      window.knowlens.onApplicationLocaleChanged?.(callback) ?? (() => {}),
    onPostUpdateReleaseNotes: (callback) => window.knowlens.onPostUpdateReleaseNotes(callback),
    acknowledgePostUpdateReleaseNotes: (version) =>
      window.knowlens.acknowledgePostUpdateReleaseNotes(version),
    skipUpdateVersion: (version) => window.knowlens.skipUpdateVersion?.(version) ?? Promise.resolve(),
    quitAndInstallUpdate: () => window.knowlens.quitAndInstallUpdate(),
    getInstalledEditors: (filePath) => window.knowlens.getInstalledEditors(filePath),
    getFileApplications: (target) => window.knowlens.getFileApplications(target),
    openFileWithApplication: (applicationId, target) =>
      window.knowlens.openFileWithApplication(applicationId, target),
    getApplicationIcon: (bundleId) =>
      window.knowlens.getApplicationIcon?.(bundleId) ?? Promise.resolve(null),
    openInEditor: (editorId, path, editorOptions) =>
      window.knowlens.openInEditor(editorId, path, editorOptions),
    executeDesktopCommand: (command) => window.knowlens.executeDesktopCommand(command),
    setApplicationLocale: (locale) => window.knowlens.setApplicationLocale(locale),
    getSystemLocale: () =>
      window.knowlens.getSystemLocale?.() ??
      Promise.resolve(resolveLocaleFromLanguageTag(navigator.language)),
    setTitleBarTheme: (theme) => window.knowlens.setTitleBarTheme(theme),
    getDeviceId: () =>
      (window as Window & { __KNOWLENS_DEVICE_ID__?: string }).__KNOWLENS_DEVICE_ID__ ?? "",
  };
}
