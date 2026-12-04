/*发起流程抽屉：选待审核 PDF → 提交，后端建审批实例 + 记 DRT 提交日期 */
import * as React from "react"
import { useTranslation } from "react-i18next"
import { IconLoader2, IconUpload } from "@tabler/icons-react"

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
import { CardField, CardFields } from "../_shared/resource-card"
import { useStartWirFlow, type WirRecord } from "./api"

/**
 * 发起流程抽屉。
 *
 * 顶部是台账的业务信息（只读、**有值才显示**）—— 这张表 289 行里 243 行没有 TML 号，
 * 摆一排「—」会让人以为界面坏了。顺序按「先看是什么，再看编号，最后看出处」：
 * 检查内容 / 别称 → 两个编号 → DC / 专业 / 提交方 / 文件类型。
 */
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

  /** 有值的那几行；空串和纯空白都算没值（台账是 Excel 导进来的，空格很常见） */
  const info = React.useMemo(() => {
    const fields: { label: string; value: string | null | undefined }[] = [
      { label: t("检查内容"), value: record?.description },
      { label: t("别称 / 中文描述"), value: record?.another_desc },
      { label: t("TML 编号"), value: record?.tml_no },
      { label: t("PMWeb 编号"), value: record?.pmweb_no },
      { label: t("所属 DC"), value: record?.dc },
      { label: t("专业"), value: record?.discipline },
      { label: t("提交方"), value: record?.from_party },
      { label: t("文件类型"), value: record?.doc_type },
    ]
    return fields.filter(
      (f): f is { label: string; value: string } =>
        typeof f.value === "string" && f.value.trim() !== ""
    )
  }, [record, t])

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
          {info.length > 0 && (
            <section
              className="rounded-md border bg-muted/40 p-3"
              aria-label={t("台账信息")}
            >
              <h3 className="mb-2 text-xs font-medium text-muted-foreground">
                {t("台账信息")}
              </h3>
              <CardFields>
                {info.map((f) => (
                  <CardField key={f.label} label={f.label}>
                    {f.value}
                  </CardField>
                ))}
              </CardFields>
            </section>
          )}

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
