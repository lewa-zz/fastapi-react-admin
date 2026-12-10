/*PM 三处共用的附件面板：指令单 · 报入 · 报出。
 *
 * 两张表（`sys_pm_si_file` / `sys_pm_quote_file`）下发同一份行结构
 * `{id, file_id, name, kind, created_time}`，列表与上传接口也只差前缀，
 * 所以渲染和「点开一个文件」这一层只写一份 —— **取数与上传仍归各页的 `api.ts`**，
 * 这个组件不 import 任何 pm-* 的 api，只认 props。
 *
 * 点开文件：能预览的（`isPreviewable`：图片 / PDF / Office / 文本…）走
 * `pages/file/preview-dialog` 那份预览弹窗（大字面图与音视频的闸门都在里面），
 * 其余直接下载。预览器要量容器尺寸，所以只在可见的弹窗里挂载、不在抽屉里内嵌。
 */
import * as React from "react"
import { useTranslation } from "react-i18next"
import { IconLoader2, IconRefresh, IconUpload } from "@tabler/icons-react"

import { formatDateTime } from "@admin/i18n"
import { Button } from "@admin/ui/components/button"
import { QueryError } from "@admin/ui/components/query-error"

import { api } from "../../api-client/client"
import { downloadFile } from "../../api-client/download"
import { Can } from "../../auth/can"
import { isPreviewable, type FileItem } from "../file/api"
import { FilePreviewDialog } from "../file/preview-dialog"

/** 附件行（`sys_pm_si_file` / `sys_pm_quote_file` 出网形态一致） */
export type PmAttachmentRow = {
  id: string
  file_id: string
  name: string
  kind: string
  created_time: string
}

/** 两处都挂在 `/api/v1/sys/files/{file_id}`（详情带 `download_url`，列表不带） */
const fileDetailUrl = (fileId: string) => `/api/v1/sys/files/${fileId}`
const fileDownloadUrl = (fileId: string) => `/api/v1/sys/files/${fileId}/download`

/** 从展示用的原始文件名取扩展名 —— 附件行里没有 `ext` 字段 */
function extOf(name: string): string {
  const dot = name.lastIndexOf(".")
  return dot > 0 ? name.slice(dot + 1).toLowerCase() : ""
}

export function PmAttachments({
  rows,
  isPending,
  isError,
  error,
  onRetry,
  refreshing = false,
  uploadPerm,
  onUpload,
  uploading = false,
  testId,
}: {
  rows: PmAttachmentRow[]
  isPending: boolean
  isError: boolean
  error: unknown
  onRetry: () => void
  /** 取数中（刷新按钮转圈用，和 `isPending` 区分：已经有一批行时不该整块变骨架） */
  refreshing?: boolean
  /** 上传权限码；不给就当这个位置只读，不画「上传附件」 */
  uploadPerm?: string
  onUpload?: (file: File) => void
  uploading?: boolean
  testId?: string
}) {
  const { t } = useTranslation()
  const [previewing, setPreviewing] = React.useState<FileItem | null>(null)
  const [busyId, setBusyId] = React.useState<string | null>(null)
  const [actionError, setActionError] = React.useState<string | null>(null)
  const fileInputRef = React.useRef<HTMLInputElement>(null)
  // 取文件详情是 await 之后才 setState 的，抽屉关掉（卸载）那一刻可能还没回来
  const aliveRef = React.useRef(true)
  React.useEffect(() => {
    aliveRef.current = true
    return () => {
      aliveRef.current = false
    }
  }, [])

  const openFile = async (row: PmAttachmentRow) => {
    setActionError(null)
    if (!isPreviewable({ ext: extOf(row.name) })) {
      // 没有对应渲染器的格式（rar / 7z / 旧版 ppt…）不弹一个「暂不支持预览」，
      // 直接按用户点它的本意下载
      try {
        await downloadFile(fileDownloadUrl(row.file_id), row.name)
      } catch (e) {
        if (aliveRef.current) setActionError(e instanceof Error ? e.message : t("下载失败"))
      }
      return
    }
    setBusyId(row.id)
    try {
      // 列表行里没有 size / type / ext，预览器要它们做闸门，所以取一次详情
      const item = await api.GET<FileItem>(fileDetailUrl(row.file_id))
      if (aliveRef.current) setPreviewing(item)
    } catch (e) {
      if (aliveRef.current) setActionError(e instanceof Error ? e.message : t("文件加载失败"))
    } finally {
      if (aliveRef.current) setBusyId(null)
    }
  }

  const onPickFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ""
    if (file) onUpload?.(file)
  }

  return (
    <div data-testid={testId}>
      <div className="mb-2 flex items-center justify-end gap-2">
        {onUpload ? (
          <Can perm={uploadPerm ?? ""} fallback={null}>
            <input ref={fileInputRef} type="file" className="hidden" onChange={onPickFile} />
            <Button
              variant="outline"
              size="sm"
              disabled={uploading}
              onClick={() => fileInputRef.current?.click()}
            >
              {uploading ? (
                <IconLoader2 className="size-4 animate-spin" />
              ) : (
                <IconUpload className="size-4" />
              )}
              {t("上传附件")}
            </Button>
          </Can>
        ) : null}
        <Button variant="ghost" size="sm" onClick={onRetry} disabled={refreshing}>
          <IconRefresh className={refreshing ? "size-4 animate-spin" : "size-4"} />
          {t("刷新")}
        </Button>
      </div>

      {actionError ? <p className="mb-2 text-sm text-destructive">{actionError}</p> : null}

      {isError ? (
        <QueryError error={error} onRetry={onRetry} />
      ) : isPending ? (
        <p className="py-4 text-center text-sm text-muted-foreground">{t("加载中…")}</p>
      ) : rows.length === 0 ? (
        <p className="py-4 text-center text-sm text-muted-foreground">{t("还没有附件")}</p>
      ) : (
        <ul className="divide-y rounded-md border">
          {rows.map((f) => (
            <li key={f.id} className="flex items-center gap-2 px-3 py-2 text-sm">
              {/* 文件名可点：蓝色 = 能点（同表格里的约定） */}
              <button
                type="button"
                className="min-w-0 flex-1 truncate text-left text-primary hover:underline disabled:opacity-60"
                title={f.name}
                disabled={busyId === f.id}
                onClick={() => void openFile(f)}
              >
                {busyId === f.id ? (
                  <IconLoader2 className="mr-1 inline size-3.5 animate-spin" />
                ) : null}
                {f.name}
              </button>
              <span className="shrink-0 text-xs tabular-nums text-muted-foreground">
                {formatDateTime(f.created_time)}
              </span>
              <span className="shrink-0 rounded bg-muted px-1.5 py-0.5 text-xs text-muted-foreground">
                {f.kind}
              </span>
            </li>
          ))}
        </ul>
      )}

      {/* 关闭即卸载（不要 keepMounted）：预览器要量容器尺寸，也顺手把 ArrayBuffer 让给 GC */}
      {previewing ? (
        <FilePreviewDialog
          file={previewing}
          onOpenChange={(o) => {
            if (!o) setPreviewing(null)
          }}
          onDownload={(f) => void downloadFile(fileDownloadUrl(f.id), f.original_name)}
        />
      ) : null}
    </div>
  )
}
