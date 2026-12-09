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

import { ApiError } from "../../api-client/errors"
import { useFieldError } from "../_shared/form-error"
import { FormField } from "../_shared/form-fields"
import { useCreateQuote, useUpdateQuote, type Quote, type QuoteBody } from "./api"

export const DC_OPTIONS = ["DC1", "DC2", "DC3", "DC4", "DC5"].map((v) => ({ value: v, label: v }))

export const PACK_OPTIONS = [
  { value: "MAIN", label: "主楼" },
  { value: "FITOUT", label: "FITOUT" },
]

const schema = z.object({
  dc: z.string().min(1, "请选择楼栋"),
  pack: z.string().min(1, "请选择标段"),
  in_no: z.string().max(64),
  remark: z.string().max(256),
})
type Values = z.infer<typeof schema>

const EMPTY: Values = { dc: "DC2", pack: "MAIN", in_no: "", remark: "" }

export function QuoteFormSheet({
  open,
  onOpenChange,
  editing,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  editing: Quote | null
}) {
  const { t } = useTranslation()
  const fe = useFieldError()
  const create = useCreateQuote()
  const update = useUpdateQuote()
  const [err, setErr] = React.useState<string | null>(null)
  const form = useForm<Values>({ resolver: zodResolver(schema) as never, defaultValues: EMPTY })

  React.useEffect(() => {
    if (!open) return
    setErr(null)
    form.reset(
      editing
        ? {
            dc: editing.dc ?? "DC2",
            pack: editing.pack ?? "MAIN",
            in_no: editing.in_no ?? "",
            remark: editing.remark ?? "",
          }
        : EMPTY,
    )
  }, [open, editing, form])

  const errs = form.formState.errors
  const pending = create.isPending || update.isPending

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="data-[side=right]:sm:max-w-xl">
        <SheetHeader>
          <SheetTitle>{editing ? t("编辑报价单") : t("发起报入报价")}</SheetTitle>
          <SheetDescription>
            {t("编号由系统在保存时自动生成（BKK03-<楼栋>[-FITOUT]-DRT-QIN-<序号>），创建后不可改。")}
          </SheetDescription>
        </SheetHeader>

        <form
          onSubmit={form.handleSubmit(async (v) => {
            setErr(null)
            const body: QuoteBody = {
              direction: "IN",
              dc: v.dc,
              pack: v.pack,
              in_no: v.in_no.trim() || null,
              si_id: null,
              party_id: null,
              remark: v.remark.trim() || null,
            }
            try {
              if (editing) await update.mutateAsync({ id: editing.id, body })
              else await create.mutateAsync(body)
              onOpenChange(false)
            } catch (e) {
              setErr(e instanceof ApiError ? e.message : t("保存失败"))
            }
          })}
          className="flex flex-1 flex-col overflow-hidden"
        >
          <div className="flex flex-1 flex-col gap-4 overflow-y-auto px-4 py-2">
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField label={t("楼栋")} error={fe(errs.dc?.message)} required>
                <Select value={form.watch("dc")} onValueChange={(v) => form.setValue("dc", v ?? "", { shouldDirty: true })}>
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
                <Select value={form.watch("pack")} onValueChange={(v) => form.setValue("pack", v ?? "", { shouldDirty: true })}>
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

            <FormField label={t("对方编号")} error={fe(errs.in_no?.message)}>
              <Input {...form.register("in_no")} autoComplete="off" placeholder="分包报价单号（可空）" />
            </FormField>

            <FormField label={t("备注")} error={fe(errs.remark?.message)}>
              <Input {...form.register("remark")} autoComplete="off" />
            </FormField>

            {err && <p className="text-sm text-destructive">{err}</p>}
          </div>

          <SheetFooter>
            <Button type="submit" disabled={pending}>
              {pending && <IconLoader2 className="size-4 animate-spin" />}
              {editing ? t("保存修改") : t("发起")}
            </Button>
            <SheetClose render={<Button variant="outline" type="button" />}>{t("取消")}</SheetClose>
          </SheetFooter>
        </form>
      </SheetContent>
    </Sheet>
  )
}
