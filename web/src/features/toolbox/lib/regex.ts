export const REGEX_MAX_TEXT_CHARS = 200000
export const REGEX_MAX_MATCHES = 1000
export const REGEX_TIMEOUT_MS = 1000

export interface RegexRunRequest {
  pattern: string
  flags: string
  text: string
  maxMatches: number
}

export interface RegexMatchInfo {
  index: number
  length: number
  value: string
  groups: (string | null)[]
  namedGroups: Record<string, string | null> | null
}

export interface RegexRunResponse {
  ok: boolean
  matches?: RegexMatchInfo[]
  truncated?: boolean
  error?: string
}

export interface RegexRunOptions {
  pattern: string
  flags: string
  text: string
  timeoutMs?: number
}

function executeInPage(options: RegexRunOptions): RegexRunResponse {
  try {
    const regex = new RegExp(options.pattern, options.flags)
    const matches: RegexMatchInfo[] = []
    const globalMode = options.flags.includes('g') || options.flags.includes('y')
    let truncated = false
    if (!globalMode) {
      const match = regex.exec(options.text)
      if (match) matches.push(toMatchInfo(match))
    } else {
      while (matches.length < REGEX_MAX_MATCHES) {
        const match = regex.exec(options.text)
        if (!match) break
        matches.push(toMatchInfo(match))
        if (match[0].length === 0) {
          const code = options.text.codePointAt(regex.lastIndex)
          regex.lastIndex += code !== undefined && code > 0xffff ? 2 : 1
        }
        if (regex.lastIndex > options.text.length) break
      }
      if (matches.length >= REGEX_MAX_MATCHES) truncated = true
    }
    return { ok: true, matches, truncated }
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : '正则执行失败' }
  }
}

function toMatchInfo(match: RegExpExecArray): RegexMatchInfo {
  let namedGroups: Record<string, string | null> | null = null
  if (match.groups) {
    namedGroups = {}
    for (const [key, value] of Object.entries(match.groups)) {
      namedGroups[key] = value ?? null
    }
  }
  return {
    index: match.index,
    length: match[0].length,
    value: match[0],
    groups: match.slice(1).map((group) => group ?? null),
    namedGroups
  }
}

const WORKER_SOURCE = `
self.onmessage = function (event) {
  var data = event.data;
  try {
    var regex = new RegExp(data.pattern, data.flags);
    var text = data.text;
    var maxMatches = data.maxMatches;
    var matches = [];
    var globalMode = data.flags.indexOf('g') !== -1 || data.flags.indexOf('y') !== -1;
    var collect = function (match) {
      var namedGroups = null;
      if (match.groups) {
        namedGroups = {};
        for (var key in match.groups) {
          if (Object.prototype.hasOwnProperty.call(match.groups, key)) {
            namedGroups[key] = match.groups[key] === undefined ? null : match.groups[key];
          }
        }
      }
      matches.push({
        index: match.index,
        length: match[0].length,
        value: match[0],
        groups: match.slice(1).map(function (group) { return group === undefined ? null : group; }),
        namedGroups: namedGroups
      });
    };
    var truncated = false;
    if (!globalMode) {
      var single = regex.exec(text);
      if (single) collect(single);
    } else {
      while (matches.length < maxMatches) {
        var current = regex.exec(text);
        if (!current) break;
        collect(current);
        if (current[0].length === 0) {
          var code = text.codePointAt(regex.lastIndex);
          regex.lastIndex += code !== undefined && code > 0xffff ? 2 : 1;
        }
        if (regex.lastIndex > text.length) break;
      }
      if (matches.length >= maxMatches) truncated = true;
    }
    self.postMessage({ ok: true, matches: matches, truncated: truncated });
  } catch (error) {
    self.postMessage({ ok: false, error: error && error.message ? error.message : '正则执行失败' });
  }
};
`

export function runRegex(options: RegexRunOptions): Promise<RegexRunResponse> {
  if (typeof Worker === 'undefined' || typeof URL.createObjectURL !== 'function') {
    return Promise.resolve(executeInPage(options))
  }
  const timeoutMs = options.timeoutMs ?? REGEX_TIMEOUT_MS
  return new Promise((resolve) => {
    const blobUrl = URL.createObjectURL(new Blob([WORKER_SOURCE], { type: 'text/javascript' }))
    let worker: Worker
    try {
      worker = new Worker(blobUrl)
    } catch {
      URL.revokeObjectURL(blobUrl)
      resolve(executeInPage(options))
      return
    }
    let settled = false
    const finish = (response: RegexRunResponse): void => {
      if (settled) return
      settled = true
      window.clearTimeout(timer)
      worker.terminate()
      URL.revokeObjectURL(blobUrl)
      resolve(response)
    }
    const timer = window.setTimeout(() => {
      finish({ ok: false, error: `正则执行超时（超过 ${timeoutMs / 1000} 秒），可能存在灾难性回溯` })
    }, timeoutMs)
    worker.onmessage = (event: MessageEvent<RegexRunResponse>) => finish(event.data)
    worker.onerror = () => finish({ ok: false, error: '正则执行器加载失败' })
    const request: RegexRunRequest = {
      pattern: options.pattern,
      flags: options.flags,
      text: options.text,
      maxMatches: REGEX_MAX_MATCHES
    }
    worker.postMessage(request)
  })
}
