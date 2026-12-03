/*发起流程抽屉：选待审核 PDF → 提交，后端建审批实例 + 记 DRT 提交日期 */
import * as React from "react"
import { useTranslation } from "react-i18next"
import { IconFileText, IconLoader2, IconUpload } from "@tabler/icons-react"

import { Button } from "@admin/ui/components/button"
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@admin/ui/components/sheet"

import { ApiError } from "../../api-client/errors"
import { useStartWirFlow, type WirRecord } from "./api"

export function WirStartFlowSheet({
  open,
  onOpenChange,
  record,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  record: WirRecord | null
}) {
  const { t } = useTranslation()
  const start = useStartWirFlow()
  const [file, setFile] = React.useState<File | null>(null)
  const [err, setErr] = React.useState<string | null>(null)
  const inputRef = React.useRef<HTMLInputElement>(null)

  React.useEffect(() => {
    if (!open) return
    setFile(null)
    setErr(null)
    if (inputRef.current) inputRef.current.value = ""
  }, [open])

  const pending = start.isPending

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="data-[side=right]:sm:max-w-lg">
        <SheetHeader>
          <SheetTitle>{t("发起流程")}</SheetTitle>
          <SheetDescription>
            {t(
              "上传待审核的 PDF，发起「WIR 业务流程」：DRT 提交 → PMX 审核 → CB 审核。"
            )}
          </SheetDescription>
        </SheetHeader>

        <div className="flex flex-1 flex-col gap-4 overflow-y-auto px-4 py-2">
          <div className="rounded-md border border-dashed p-4 text-sm text-muted-foreground">
            <div className="flex items-center gap-2">
              <IconFileText className="size-4" />
              {record?.tml_no ?? record?.pmweb_no ?? record?.description ?? ""}
            </div>
            <div className="mt-1 text-xs">
              {t("批复状态：{{status}}", {
                status: record?.doc_status ?? "—",
              })}
            </div>
          </div>

          <label
            htmlFor="wir-review-pdf"
            className="flex cursor-pointer flex-col items-center gap-2 rounded-md border border-dashed p-6 text-center hover:bg-accent/40"
          >
            <IconUpload className="size-6 text-muted-foreground" />
            <span className="text-sm">
              {file ? file.name : t("选择待审核 PDF")}
            </span>
            <span className="text-xs text-muted-foreground">
              {t("只接受 PDF 文件")}
            </span>
            <input
              id="wir-review-pdf"
              ref={inputRef}
              type="file"
              accept="application/pdf"
              className="sr-only"
              onChange={(e) => {
                const picked = e.target.files?.[0] ?? null
                setFile(picked)
                setErr(null)
              }}
            />
          </label>

          {err && <p className="text-sm text-destructive">{err}</p>}
        </div>

        <SheetFooter>
          <Button
            type="button"
            disabled={pending || !file}
            onClick={async () => {
              if (!record || !file) return
              setErr(null)
              try {
                await start.mutateAsync({ id: record.id, file })
                onOpenChange(false)
              } catch (e) {
                setErr(e instanceof ApiError ? e.message : t("发起失败"))
              }
            }}
          >
            {pending && <IconLoader2 className="size-4 animate-spin" />}
            {t("提交发起")}
          </Button>
          <SheetClose render={<Button variant="outline" type="button" />}>
            {t("取消")}
          </SheetClose>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  )
}
