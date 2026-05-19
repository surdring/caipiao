import React, { createContext, useContext, useState } from 'react';
import { ChevronDown, Eye, EyeOff, RefreshCw, Check, Settings, Play, Loader2 } from 'lucide-react';
import { ModelConfigVariant, UseModelConfigReturn } from './types';

const ModelConfigContext = createContext<UseModelConfigReturn | null>(null);

function useModelConfigContext(): UseModelConfigReturn {
  const ctx = useContext(ModelConfigContext);
  if (!ctx) throw new Error('ModelConfig 子组件必须在 ModelConfigRoot 内使用');
  return ctx;
}

export function ModelConfigRoot({
  config,
  children,
}: {
  config: UseModelConfigReturn;
  children: React.ReactNode;
}) {
  return (
    <ModelConfigContext.Provider value={config}>
      {children}
    </ModelConfigContext.Provider>
  );
}

export function ModelProviderSelect({ config }: { config?: UseModelConfigReturn }) {
  const ctx = config || useModelConfigContext();
  const { activeProviderId, providerPresets, handleSwitchProvider } = ctx;

  return (
    <div className="relative">
      <select
        value={activeProviderId}
        onChange={(e) => handleSwitchProvider(e.target.value)}
        className="w-full appearance-none bg-q-base/50 border border-q-border/40 rounded px-3 py-2 text-sm text-q-dark focus:outline-none focus:border-q-accent/50 pr-8"
      >
        <option value="server">服务器默认</option>
        {providerPresets.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </select>
      <ChevronDown className="absolute right-2 top-1/2 -translate-y-1/2 w-4 h-4 text-q-muted pointer-events-none" />
    </div>
  );
}

export function ModelKeyInput({ config }: { config?: UseModelConfigReturn }) {
  const ctx = config || useModelConfigContext();
  const { activeProviderId, currentConfig, updateProvider } = ctx;
  const [showKey, setShowKey] = useState(false);

  const isLocalProvider = currentConfig.baseUrl?.includes('localhost') || currentConfig.baseUrl?.includes('127.0.0.1');

  if (activeProviderId === 'server' && isLocalProvider) return null;

  return (
    <div className="relative">
      <label className="text-xs text-q-muted mb-1 block">
        API Key {isLocalProvider ? '(本地模型无需填写)' : ''}
      </label>
      <div className="flex gap-1">
        <input
          type={showKey ? 'text' : 'password'}
          value={currentConfig.apiKey}
          onChange={(e) => updateProvider({ apiKey: e.target.value })}
          placeholder={isLocalProvider ? '本地模型可留空' : '输入 API Key'}
          className="flex-1 bg-q-base/50 border border-q-border/40 rounded px-3 py-2 text-sm text-q-dark focus:outline-none focus:border-q-accent/50"
        />
        <button
          onClick={() => setShowKey(!showKey)}
          className="px-2 text-q-muted hover:text-q-heading transition-colors"
          title={showKey ? '隐藏' : '显示'}
        >
          {showKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
        </button>
      </div>
    </div>
  );
}

export function ModelSelect({ config }: { config?: UseModelConfigReturn }) {
  const ctx = config || useModelConfigContext();
  const {
    activeProviderId,
    currentConfig,
    modelsInfo,
    filteredModels,
    safeFreeModels,
    fetchingModels,
    fetchModelsError,
    modelInput,
    showFreeOnly,
    updateProvider,
    handleFetchModels,
    setShowFreeOnly,
    setModelInput,
  } = ctx;

  const [dropdownOpen, setDropdownOpen] = useState(false);

  if (activeProviderId === 'server') {
    if (!modelsInfo) return (
      <div>
        <label className="text-xs text-q-muted mb-1 block">模型</label>
        <input
          type="text"
          value={currentConfig.selectedModel}
          onChange={(e) => updateProvider({ selectedModel: e.target.value })}
          placeholder="输入模型名称 (如 gemma-4-26B-A4B)"
          className="w-full bg-q-base/50 border border-q-border/40 rounded px-3 py-2 text-sm text-q-dark focus:outline-none focus:border-q-accent/50"
        />
      </div>
    );
    const serverModels = modelsInfo.models;
    if (serverModels.length <= 1) {
      return (
        <div>
          <label className="text-xs text-q-muted mb-1 block">模型</label>
          <input
            type="text"
            value={currentConfig.selectedModel || modelsInfo.default}
            onChange={(e) => updateProvider({ selectedModel: e.target.value })}
            placeholder={modelsInfo.default || '输入模型名称'}
            className="w-full bg-q-base/50 border border-q-border/40 rounded px-3 py-2 text-sm text-q-dark focus:outline-none focus:border-q-accent/50"
          />
        </div>
      );
    }
    return (
      <div>
        <label className="text-xs text-q-muted mb-1 block">模型</label>
        <select
          value={currentConfig.selectedModel}
          onChange={(e) => updateProvider({ selectedModel: e.target.value })}
          className="w-full bg-q-base/50 border border-q-border/40 rounded px-3 py-2 text-sm text-q-dark focus:outline-none focus:border-q-accent/50"
        >
          {serverModels.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
      </div>
    );
  }

  const hasModels = currentConfig.models.length > 0;

  return (
    <div>
      <label className="text-xs text-q-muted mb-1 block">模型</label>
      {hasModels ? (
        <div className="relative">
          <div className="flex gap-1">
            <div className="relative flex-1">
              <input
                type="text"
                value={modelInput || currentConfig.selectedModel}
                onChange={(e) => {
                  setModelInput(e.target.value);
                  setDropdownOpen(true);
                }}
                onFocus={() => setDropdownOpen(true)}
                onBlur={() => setTimeout(() => setDropdownOpen(false), 200)}
                placeholder="搜索或选择模型"
                className="w-full bg-q-base/50 border border-q-border/40 rounded px-3 py-2 text-sm text-q-dark focus:outline-none focus:border-q-accent/50 pr-8"
              />
              <ChevronDown
                className="absolute right-2 top-1/2 -translate-y-1/2 w-4 h-4 text-q-muted pointer-events-none"
              />
            </div>
            <button
              onClick={handleFetchModels}
              disabled={fetchingModels}
              className="px-2 text-q-muted hover:text-q-heading transition-colors disabled:opacity-40"
              title="刷新模型列表"
            >
              <RefreshCw className={`w-4 h-4 ${fetchingModels ? 'animate-spin' : ''}`} />
            </button>
          </div>
          {dropdownOpen && filteredModels.length > 0 && (
            <div className="absolute z-20 mt-1 w-full bg-q-paper border border-q-border/30 rounded shadow-lg max-h-48 overflow-y-auto">
              {filteredModels.map((m) => (
                <button
                  key={m}
                  onMouseDown={() => {
                    updateProvider({ selectedModel: m });
                    setModelInput('');
                    setDropdownOpen(false);
                  }}
                  className={`w-full text-left px-3 py-2 text-sm hover:bg-q-base/50 transition-colors ${
                    m === currentConfig.selectedModel
                      ? 'text-q-accent font-medium'
                      : 'text-q-dark'
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>
          )}
          {safeFreeModels.length > 0 && (
            <label className="flex items-center gap-1.5 mt-1.5 text-xs text-q-muted cursor-pointer">
              <input
                type="checkbox"
                checked={showFreeOnly}
                onChange={(e) => setShowFreeOnly(e.target.checked)}
                className="rounded border-q-border/40"
              />
              只显示免费模型
            </label>
          )}
        </div>
      ) : (
        <div>
          <div className="flex gap-1">
            <input
              type="text"
              value={currentConfig.selectedModel}
              onChange={(e) => updateProvider({ selectedModel: e.target.value })}
              placeholder="输入模型名称"
              className="flex-1 bg-q-base/50 border border-q-border/40 rounded px-3 py-2 text-sm text-q-dark focus:outline-none focus:border-q-accent/50"
            />
            <button
              onClick={handleFetchModels}
              disabled={fetchingModels}
              className="px-2 text-q-muted hover:text-q-heading transition-colors disabled:opacity-40"
              title="获取模型列表"
            >
              <RefreshCw className={`w-4 h-4 ${fetchingModels ? 'animate-spin' : ''}`} />
            </button>
          </div>
          <button
            onClick={handleFetchModels}
            disabled={fetchingModels}
            className="mt-1.5 text-xs text-q-accent hover:text-q-heading transition-colors"
          >
            {fetchingModels ? '获取中...' : '从 Provider 获取模型列表'}
          </button>
        </div>
      )}
      {fetchModelsError && (
        <p className="text-xs text-red-600/70 mt-1">{fetchModelsError}</p>
      )}
    </div>
  );
}

export function ModelAdvancedSettings({ config }: { config?: UseModelConfigReturn }) {
  const ctx = config || useModelConfigContext();
  const { activeProviderId, currentConfig, advancedSettingsOpen, updateProvider, setAdvancedSettingsOpen } = ctx;

  return (
    <div>
      <button
        onClick={() => setAdvancedSettingsOpen(!advancedSettingsOpen)}
        className="flex items-center gap-1 text-xs text-q-muted hover:text-q-heading transition-colors"
      >
        <Settings className="w-3.5 h-3.5" />
        高级设置
        <ChevronDown
          className={`w-3 h-3 transition-transform ${advancedSettingsOpen ? 'rotate-180' : ''}`}
        />
      </button>
      {advancedSettingsOpen && (
        <div className="mt-2">
          <label className="text-xs text-q-muted mb-1 block">Base URL</label>
          <input
            type="text"
            value={currentConfig.baseUrl}
            onChange={(e) => updateProvider({ baseUrl: e.target.value })}
            placeholder="https://api.openai.com/v1 或 http://localhost:8080/v1"
            className="w-full bg-q-base/50 border border-q-border/40 rounded px-3 py-2 text-sm text-q-dark focus:outline-none focus:border-q-accent/50"
          />
          {activeProviderId === 'server' && (
            <p className="text-xs text-yellow-600/70 mt-1">
              💡 修改 Base URL 可连接本地模型（如 Ollama: http://localhost:11434/v1）
            </p>
          )}
        </div>
      )}
    </div>
  );
}

export function ModelTestButton({ config }: { config?: UseModelConfigReturn }) {
  const ctx = config || useModelConfigContext();
  const { testingModel, testResult, handleTestModel, effectiveConfig } = ctx;

  if (!effectiveConfig.apiKey && !effectiveConfig.baseUrl) return null;

  const isSuccess = testResult?.success === true;
  const isError = testResult?.success === false;

  const btnClass = `flex items-center gap-1.5 px-3 py-1.5 text-xs rounded border transition-all disabled:opacity-40 ${
    isSuccess
      ? 'bg-green-50 text-green-700 border-green-200'
      : isError
        ? 'bg-red-50 text-red-700 border-red-200'
        : 'bg-q-base/30 text-q-body border-q-border/30 hover:bg-q-base/50 hover:text-q-heading'
  }`;

  const parseErrorMessage = (error: string): { title: string; detail: string; suggestion?: string } => {
    if (error.includes('429')) {
      if (error.includes('free') || error.includes(':free')) {
        return {
          title: '免费模型限流',
          detail: '当前使用的免费模型达到速率限制',
          suggestion: '建议切换到付费版本（去掉 :free 后缀）或使用其他提供商',
        };
      }
      return {
        title: '请求过于频繁',
        detail: 'API 调用频率超过限制',
        suggestion: '请稍后重试，或使用其他 AI 提供商',
      };
    }
    if (error.includes('401') || error.includes('Invalid API key')) {
      return {
        title: 'API Key 无效',
        detail: '请检查 API Key 是否正确',
        suggestion: '在提供商官网获取有效的 API Key',
      };
    }
    if (error.includes('403')) {
      return {
        title: '权限不足',
        detail: '当前 API Key 无权访问该模型',
        suggestion: '请检查账户余额或模型访问权限',
      };
    }
    return { title: '连接失败', detail: error };
  };

  const parsedError = isError && testResult ? parseErrorMessage(testResult.error) : null;

  return (
    <div>
      <button onClick={handleTestModel} disabled={testingModel} className={btnClass}>
        {testingModel && <><Loader2 className="w-3.5 h-3.5 animate-spin" /> 测试中...</>}
        {isSuccess && <><Check className="w-3.5 h-3.5" /> 测试通过 ({testResult!.latency}ms)</>}
        {isError && <>测试失败，重试</>}
        {!testingModel && !isSuccess && !isError && <><Play className="w-3.5 h-3.5" /> 测试连接</>}
      </button>
      {testResult && (
        <div className={`mt-2 p-2 rounded text-xs ${isSuccess ? 'bg-green-50/70 text-green-800' : 'bg-red-50/70 text-red-800'}`}>
          {isSuccess ? (
            <div className="space-y-0.5">
              <div>✅ 连接成功</div>
              <div>模型: {testResult.model}</div>
              <div>响应: {testResult.reply}</div>
              <div>延迟: {testResult.latency}ms</div>
            </div>
          ) : parsedError ? (
            <div className="space-y-1">
              <div className="font-medium">❌ {parsedError.title}</div>
              <div>{parsedError.detail}</div>
              {parsedError.suggestion && (
                <div className="text-yellow-700 mt-1 pt-1 border-t border-yellow-200">
                  💡 {parsedError.suggestion}
                </div>
              )}
            </div>
          ) : (
            <div>❌ {testResult.error}</div>
          )}
        </div>
      )}
    </div>
  );
}

interface ModelConfigProps {
  config: UseModelConfigReturn;
  title?: string;
  variant?: ModelConfigVariant;
  onDone?: () => void;
}

export function ModelConfig({
  config,
  title = 'AI 配置',
  variant = 'default',
  onDone,
}: ModelConfigProps) {
  const { settingsOpen, setSettingsOpen, configSaved, handleSaveConfig } = config;

  if (variant === 'compact') {
    return (
      <ModelConfigRoot config={config}>
        <div className="flex items-center gap-2">
          <ModelProviderSelect />
          <ModelSelect />
        </div>
      </ModelConfigRoot>
    );
  }

  if (variant === 'modal-content') {
    return (
      <ModelConfigRoot config={config}>
        <div className="flex flex-col gap-4">
          <div>
            <label className="text-xs text-q-muted mb-1 block">提供商</label>
            <ModelProviderSelect />
          </div>
          <ModelKeyInput />
          <ModelSelect />
          <ModelAdvancedSettings />
          <ModelTestButton />
          <div className="flex justify-end gap-2 pt-2 border-t border-q-border/20">
            {onDone && (
              <button
                onClick={onDone}
                className="px-4 py-1.5 text-xs text-q-body hover:text-q-heading transition-colors"
              >
                完成
              </button>
            )}
            <button
              onClick={handleSaveConfig}
              className={`flex items-center gap-1 px-4 py-1.5 text-xs rounded transition-all ${
                configSaved
                  ? 'bg-green-50 text-green-700 border border-green-200'
                  : 'bg-q-accent text-white hover:bg-q-heading'
              }`}
            >
              {configSaved ? (
                <>
                  <Check className="w-3.5 h-3.5" /> 已保存
                </>
              ) : (
                '保存默认'
              )}
            </button>
          </div>
        </div>
      </ModelConfigRoot>
    );
  }

  return (
    <ModelConfigRoot config={config}>
      <div className="border border-q-border/20 rounded bg-q-paper">
        <button
          onClick={() => setSettingsOpen(!settingsOpen)}
          className="w-full flex items-center justify-between px-4 py-3 text-sm text-q-heading hover:bg-q-base/30 transition-colors"
        >
          <span className="flex items-center gap-2">
            <Settings className="w-4 h-4 text-q-accent/70" />
            {title}
          </span>
          <ChevronDown
            className={`w-4 h-4 text-q-muted transition-transform ${settingsOpen ? 'rotate-180' : ''}`}
          />
        </button>
        {settingsOpen && (
          <div className="px-4 pb-4 flex flex-col gap-3 border-t border-q-border/10 pt-3">
            <div>
              <label className="text-xs text-q-muted mb-1 block">提供商</label>
              <ModelProviderSelect />
            </div>
            <ModelKeyInput />
            <ModelSelect />
            <ModelAdvancedSettings />
            <ModelTestButton />
            <div className="flex justify-end pt-1">
              <button
                onClick={handleSaveConfig}
                className={`flex items-center gap-1 px-3 py-1.5 text-xs rounded transition-all ${
                  configSaved
                    ? 'bg-green-50 text-green-700 border border-green-200'
                    : 'bg-q-accent text-white hover:bg-q-heading'
                }`}
              >
                {configSaved ? (
                  <>
                    <Check className="w-3 h-3" /> 已保存
                  </>
                ) : (
                  '保存默认'
                )}
              </button>
            </div>
          </div>
        )}
      </div>
    </ModelConfigRoot>
  );
}