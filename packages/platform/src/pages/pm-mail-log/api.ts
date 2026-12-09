/** @file 邮件日志 API
 * 类型 · query key · queryOptions · mutation
 *
 * 接口前缀是 `/api/v1/sys/pm/mails*`（插件 `extend = "admin"` 多一层 `/sys`，同 doc-seq / si）。
 *
 * ⚠️ 只读 + 测试发信，没有增删改：
 * - `GET /sys/pm/mails`（`pm:mail:list`）分页查日志
 * - `POST /sys/pm/mails/test`（`pm:mail:test`）发测试邮件，成功返回一条 `pm_mail_log` 行，
 *   失败（如 `EMAIL_PASSWORD` 未配置）后端返回 400，`msg` 是原文 —— 调用方要把原文展示出来。
 */
import {
  queryOptions,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query"

import { api, type PageData } from "../../api-client/client"

/** 雪花 ID 一律字符串，不要 `Number()`（硬纪律 6） */
export type MailLog = {
  id: string
  /** 业务类型（SI 指令单 / QUOTE 报价） */
  biz_type: string
  biz_id: string | null
  biz_no: string | null
  /** 收件人（多个逗号分隔） */
  to_addrs: string | null
  cc_addrs: string | null
  subject: string | null
  /** 发送结果（OK 成功 / FAIL 失败） */
  result: string
  error: string | null
  operator_id: string | null
  created_time: string
}

export type MailLogListParams = {
  page: number
  size: number
  biz_type?: string
}

const BASE = "/api/v1/sys/pm/mails"

export const mailLogKeys = {
  all: ["pm-mail-log"] as const,
  list: (p: MailLogListParams) => [...mailLogKeys.all, p] as const,
}

function qs(p: MailLogListParams): string {
  const s = new URLSearchParams()
  s.set("page", String(p.page))
  s.set("size", String(p.size))
  if (p.biz_type) s.set("biz_type", p.biz_type)
  return s.toString()
}

export const mailLogsQuery = (p: MailLogListParams) =>
  queryOptions({
    queryKey: mailLogKeys.list(p),
    queryFn: () => api.GET<PageData<MailLog>>(`${BASE}?${qs(p)}`),
    placeholderData: (prev) => prev,
  })

/**
 * 发测试邮件。`subject` / `content` 可空 —— 空则不传，后端用自己的默认值。
 *
 * 🔴 `suppressErrorToast`：失败要展示后端返回的 `msg` **原文**（例如「未配置发件密码
 * （EMAIL_PASSWORD）…」），所以关掉全局 toast，由调用方 `catch` 里拿 `ApiError.message`。
 */
export function useSendTestMail() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({
      toAddrs,
      subject,
      content,
    }: {
      toAddrs: string
      subject?: string
      content?: string
    }) => {
      const s = new URLSearchParams()
      s.set("to_addrs", toAddrs)
      if (subject) s.set("subject", subject)
      if (content) s.set("content", content)
      return api.POST<MailLog>(`${BASE}/test?${s.toString()}`)
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: mailLogKeys.all }),
    meta: { suppressErrorToast: true },
  })
}
