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
import { useCreateWorkItem, useUpdateWorkItem, type WorkItem, type WorkItemBody } from "./api"

export const DC_OPTIONS = ["DC1", "DC2", "DC3", "DC4", "DC5"].map((v) => ({ value: v, label: v }))

const ACTIVE_OPTIONS = [
  { value: "true", label: "启用" },
  { value: "false", label: "停用" },
]

const schema = z.object({
  dc: z.string().min(1, "请选择楼栋"),
  discipline: z.string().trim().min(1, "请输入专业").max(64),
  name_cn: z.string().trim().min(1, "请输入中文名").max(128),
  code: z.string().trim().max(16),
  name_en: z.string().max(256),
  unit: z.string().max(32),
  qty: z.string(),
  in_price: z.string(),
  out_price: z.string(),
  remark: z.string().max(256),
  active: z.string(),
})
type Values = z.infer<typeof schema>

const EMPTY: Values = {
  dc: "DC1",
  discipline: "",
  name_cn: "",
  code: "",
  name_en: "",
  unit: "",
  qty: "",
  in_price: "",
  out_price: "",
  remark: "",
  active: "true",
}

const asText = (v: string | null | undefined) => v ?? ""
const emptyToNull = (v: string) => (v.trim() === "" ? null : v.trim())

export function WorkItemFormSheet({
  open,
  onOpenChange,
  editing,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  editing: WorkItem | null
}) {
  const { t } = useTranslation()
  const fe = useFieldError()
  const create = useCreateWorkItem()
  const update = useUpdateWorkItem()
  const [err, setErr] = React.useState<string | null>(null)
  const form = useForm<Values>({ resolver: zodResolver(schema) as never, defaultValues: EMPTY })

  React.useEffect(() => {
    if (!open) return
    setErr(null)
    form.reset(
      editing
        ? {
            dc: editing.dc ?? "DC1",
            discipline: editing.discipline ?? "",
            name_cn: editing.name_cn ?? "",
            code: editing.code ?? "",
            name_en: editing.name_en ?? "",
            unit: editing.unit ?? "",
            qty: asText(String(editing.qty ?? "")),
            in_price: asText(String(editing.in_price ?? "")),
            out_price: asText(String(editing.out_price ?? "")),
            remark: editing.remark ?? "",
            active: editing.active ? "true" : "false",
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
          <SheetTitle>{editing ? t("编辑工作量项") : t("新增工作量项")}</SheetTitle>
          <SheetDescription>
            {t("编号（WK-001）创建后不可改。数量 / 价格可留空（还没报过价）。")}
          </SheetDescription>
        </SheetHeader>

        <form
          onSubmit={form.handleSubmit(async (v) => {
            setErr(null)
            const body: WorkItemBody = {
              dc: v.dc,
              discipline: v.discipline.trim(),
              name_cn: v.name_cn.trim(),
              name_en: emptyToNull(v.name_en),
              unit: emptyToNull(v.unit),
              qty: emptyToNull(v.qty),
              in_price: emptyToNull(v.in_price),
              out_price: emptyToNull(v.out_price),
              remark: emptyToNull(v.remark),
              active: v.active === "true",
            }
            if (!editing) body.code = emptyToNull(v.code)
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
          <div className="flex flex-1 flex-col gap-4 overflow-y-auto overflow-x-hidden px-4 py-2">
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
              <FormField label={t("编号")} error={fe(errs.code?.message)}>
                <Input
                  {...form.register("code")}
                  autoComplete="off"
                  placeholder="WK-001"
                  disabled={!!editing}
                />
              </FormField>
            </div>

            <FormField label={t("中文名")} error={fe(errs.name_cn?.message)} required>
              <Input {...form.register("name_cn")} autoComplete="off" />
            </FormField>

            <div className="grid gap-4 sm:grid-cols-2">
              <FormField label={t("专业")} error={fe(errs.discipline?.message)} required>
                <Input {...form.register("discipline")} autoComplete="off" placeholder="电气 / 给排水 / 弱电…" />
              </FormField>
              <FormField label={t("单位")} error={fe(errs.unit?.message)}>
                <Input {...form.register("unit")} autoComplete="off" />
              </FormField>
            </div>

            <FormField label={t("英文名")} error={fe(errs.name_en?.message)}>
              <Input {...form.register("name_en")} autoComplete="off" />
            </FormField>

            <div className="grid gap-4 sm:grid-cols-3">
              <FormField label={t("数量")} error={fe(errs.qty?.message)}>
                <Input {...form.register("qty")} autoComplete="off" inputMode="decimal" />
              </FormField>
              <FormField label={t("报入价")} error={fe(errs.in_price?.message)}>
                <Input {...form.register("in_price")} autoComplete="off" inputMode="decimal" />
              </FormField>
              <FormField label={t("报出价")} error={fe(errs.out_price?.message)}>
                <Input {...form.register("out_price")} autoComplete="off" inputMode="decimal" />
              </FormField>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <FormField label={t("状态")} error={fe(errs.active?.message)}>
                <Select
                  value={form.watch("active")}
                  onValueChange={(v) => form.setValue("active", v ?? "true", { shouldDirty: true })}
                >
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {ACTIVE_OPTIONS.map((o) => (
                      <SelectItem key={o.value} value={o.value}>
                        {o.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </FormField>
              <FormField label={t("备注")} error={fe(errs.remark?.message)}>
                <Input {...form.register("remark")} autoComplete="off" />
              </FormField>
            </div>

            {err && <p className="text-sm text-destructive">{err}</p>}
          </div>

          <SheetFooter>
            <Button type="submit" disabled={pending}>
              {pending && <IconLoader2 className="size-4 animate-spin" />}
              {editing ? t("保存修改") : t("新增")}
            </Button>
            <SheetClose render={<Button variant="outline" type="button" />}>{t("取消")}</SheetClose>
          </SheetFooter>
        </form>
      </SheetContent>
    </Sheet>
  )
}
