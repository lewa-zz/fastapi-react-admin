/*新增 / 编辑抽屉（react-hook-form + zod）*/
import * as React from "react"
import { useTranslation } from "react-i18next"
import { useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { z } from "zod"
import { IconLoader2 } from "@tabler/icons-react"

import { Button } from "@admin/ui/components/button"
import { Input } from "@admin/ui/components/input"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@admin/ui/components/select"
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@admin/ui/components/sheet"
import { Textarea } from "@admin/ui/components/textarea"

import { ApiError } from "../../api-client/errors"
import { useFieldError } from "../_shared/form-error"
import { FormField } from "../_shared/form-fields"
import { useCreateSi, useUpdateSi, type Si, type SiBody } from "./api"

export const DC_OPTIONS = ["DC1", "DC2", "DC3", "DC4", "DC5"].map((v) => ({
  value: v,
  label: v,
}))

export const PACK_OPTIONS = [
  { value: "MAIN", label: "主楼" },
  { value: "FITOUT", label: "FITOUT" },
]

/** 日期时间入参用 ISO 串（后端是 TimeZone 列），空 = 不填 */
const schema = z.object({
  dc: z.string().min(1, "请选择楼栋"),
  pack: z.string().min(1, "请选择标段"),
  title: z.string().trim().min(1, "请输入标题").max(256),
  content: z.string(),
  issued_by: z.string().max(128),
  /** 发出方编号（对方自己的编号，可空） */
  issued_no: z.string().max(64),
  issued_date: z.string(),
  reply_due: z.string(),
  remark: z.string().max(256),
})
type Values = z.infer<typeof schema>

const EMPTY: Values = {
  dc: "DC1",
  pack: "MAIN",
  title: "",
  content: "",
  issued_by: "",
  issued_no: "",
  issued_date: "",
  reply_due: "",
  remark: "",
}

const asText = (v: string | null | undefined) => v ?? ""

export function SiFormSheet({
  open,
  onOpenChange,
  editing,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  editing: Si | null
}) {
  const { t } = useTranslation()
  const fe = useFieldError()
  const create = useCreateSi()
  const update = useUpdateSi()
  const [err, setErr] = React.useState<string | null>(null)
  const form = useForm<Values>({
    resolver: zodResolver(schema) as never,
    defaultValues: EMPTY,
  })

  React.useEffect(() => {
    if (!open) return
    setErr(null)
    form.reset(
      editing
        ? {
            dc: editing.dc ?? "DC1",
            pack: editing.pack ?? "MAIN",
            title: editing.title ?? "",
            content: editing.content ?? "",
            issued_by: editing.issued_by ?? "",
            issued_no: editing.issued_no ?? "",
            issued_date: asText(editing.issued_date),
            reply_due: asText(editing.reply_due),
            remark: editing.remark ?? "",
          }
        : EMPTY,
    )
  }, [open, editing, form])

  const errs = form.formState.errors
  const pending = create.isPending || update.isPending

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="data-[side=right]:sm:max-w-2xl">
        <SheetHeader>
          <SheetTitle>
            {editing ? t("编辑指令单") : t("发起指令单")}
          </SheetTitle>
          <SheetDescription>
            {t("编号由系统在保存时自动生成（BKK03-<楼栋>[-FITOUT]-DRT-AUT-<序号>），创建后不可改。")}
          </SheetDescription>
        </SheetHeader>

        <form
          onSubmit={form.handleSubmit(async (v) => {
            setErr(null)
            const body: SiBody = {
              dc: v.dc,
              pack: v.pack,
              title: v.title.trim(),
              content: v.content.trim() || null,
              issued_by: v.issued_by.trim() || null,
              issued_no: v.issued_no.trim() || null,
              issued_date: v.issued_date || null,
              reply_due: v.reply_due || null,
              remark: v.remark.trim() || null,
            }
            try {
              if (editing) await update.mutateAsync({ id: editing.id, body })
              else await create.mutateAsync(body)
              onOpenChange(false)
            } catch (e) {
              setErr(
                e instanceof ApiError ? e.message : t("保存失败"),
              )
            }
          })}
          className="flex flex-1 flex-col overflow-hidden"
        >
          <div className="flex flex-1 flex-col gap-4 overflow-y-auto overflow-x-hidden px-4 py-2">
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField label={t("楼栋")} error={fe(errs.dc?.message)} required>
                <Select
                  value={form.watch("dc")}
                  onValueChange={(v) => form.setValue("dc", v ?? "", { shouldDirty: true })}
                >
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {DC_OPTIONS.map((o) => (
                      <SelectItem key={o.value} value={o.value}>
                        {o.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </FormField>
              <FormField label={t("标段")} error={fe(errs.pack?.message)} required>
                <Select
                  value={form.watch("pack")}
                  onValueChange={(v) => form.setValue("pack", v ?? "", { shouldDirty: true })}
                >
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {PACK_OPTIONS.map((o) => (
                      <SelectItem key={o.value} value={o.value}>
                        {o.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </FormField>
            </div>

            <FormField label={t("标题")} error={fe(errs.title?.message)} required>
              <Input {...form.register("title")} autoComplete="off" />
            </FormField>

            <FormField label={t("指令内容")} error={fe(errs.content?.message)}>
              <Textarea rows={6} {...form.register("content")} />
            </FormField>

            <div className="grid gap-4 sm:grid-cols-2">
              <FormField label={t("发出方")} error={fe(errs.issued_by?.message)}>
                <Input {...form.register("issued_by")} autoComplete="off" />
              </FormField>
              {/* 对方自己的编号：和系统生成的 si_no 是两件事，所以单独一栏、可留空 */}
              <FormField
                label={t("发出方编号")}
                hint={t("对方单据上的编号，可留空")}
                error={fe(errs.issued_no?.message)}
              >
                <Input {...form.register("issued_no")} autoComplete="off" />
              </FormField>
            </div>

            <FormField label={t("备注")} error={fe(errs.remark?.message)}>
              <Input {...form.register("remark")} autoComplete="off" />
            </FormField>

            <div className="grid gap-4 sm:grid-cols-2">
              <FormField
                label={t("收到日期")}
                hint={t("格式 YYYY-MM-DDTHH:mm，可留空")}
                error={fe(errs.issued_date?.message)}
              >
                <Input {...form.register("issued_date")} placeholder="2026-12-09T10:00" autoComplete="off" />
              </FormField>
              <FormField
                label={t("要求完成时间")}
                hint={t("格式 YYYY-MM-DDTHH:mm，可留空")}
                error={fe(errs.reply_due?.message)}
              >
                <Input {...form.register("reply_due")} placeholder="2026-12-20T18:00" autoComplete="off" />
              </FormField>
            </div>

            {err && <p className="text-sm text-destructive">{err}</p>}
          </div>

          <SheetFooter>
            <Button type="submit" disabled={pending}>
              {pending && <IconLoader2 className="size-4 animate-spin" />}
              {editing ? t("保存修改") : t("发起")}
            </Button>
            <SheetClose render={<Button variant="outline" type="button" />}>
              {t("取消")}
            </SheetClose>
          </SheetFooter>
        </form>
      </SheetContent>
    </Sheet>
  )
}
