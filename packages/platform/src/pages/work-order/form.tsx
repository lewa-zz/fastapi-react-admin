/*发起工单抽屉（react-hook-form + zod）—— 提交即建单并发起审批 */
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
import { useCreateWorkOrder, type WorkOrderBody } from "./api"

// 长度和后端列一致（`UniversalStr` 的 n）；后端 `ColumnLengthChecked` 才是权威，这里只为当场报错
const schema = z.object({
  title: z.string().min(1, "请输入标题").max(128),
  description: z.string().max(2000).optional(),
  priority: z.enum(["high", "medium", "low"]),
})
type Values = z.infer<typeof schema>

const EMPTY: Values = { title: "", description: "", priority: "medium" }

export function WorkOrderFormSheet({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
}) {
  const { t } = useTranslation()
  const fe = useFieldError()
  const create = useCreateWorkOrder()
  const [err, setErr] = React.useState<string | null>(null)
  const form = useForm<Values>({
    resolver: zodResolver(schema) as never,
    defaultValues: EMPTY,
  })

  React.useEffect(() => {
    if (!open) return
    setErr(null)
    form.reset(EMPTY)
  }, [open, form])

  const priorityItems: Record<string, string> = {
    high: t("高"),
    medium: t("中"),
    low: t("低"),
  }

  const errs = form.formState.errors
  const pending = create.isPending

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="data-[side=right]:sm:max-w-xl">
        <SheetHeader>
          <SheetTitle>{t("发起工单审批")}</SheetTitle>
          <SheetDescription>
            {t("填工单信息，提交后自动发起审批（直属主管审批）。")}
          </SheetDescription>
        </SheetHeader>

        <form
          onSubmit={form.handleSubmit(async (v) => {
            setErr(null)
            const body: WorkOrderBody = {
              title: v.title.trim(),
              description: v.description?.trim() || null,
              priority: v.priority,
            }
            try {
              await create.mutateAsync(body)
              onOpenChange(false)
            } catch (e) {
              setErr(e instanceof ApiError ? e.message : t("提交失败"))
            }
          })}
          className="flex flex-1 flex-col overflow-hidden"
        >
          <div className="flex flex-1 flex-col gap-4 overflow-y-auto px-4 py-2">
            <FormField label={t("工单标题")} error={fe(errs.title?.message)}>
              <Input
                {...form.register("title")}
                placeholder={t("例如：3楼机房装桥架")}
                autoComplete="off"
              />
            </FormField>

            <FormField label={t("优先级")} error={fe(errs.priority?.message)}>
              <Select
                value={form.watch("priority")}
                items={priorityItems}
                onValueChange={(v) =>
                  form.setValue("priority", v as Values["priority"], {
                    shouldDirty: true,
                  })
                }
              >
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(priorityItems).map(([value, label]) => (
                    <SelectItem key={value} value={value}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </FormField>

            <FormField label={t("工单描述")} error={fe(errs.description?.message)}>
              <Textarea rows={3} {...form.register("description")} />
            </FormField>

            {err && <p className="text-sm text-destructive">{err}</p>}
          </div>

          <SheetFooter>
            <Button type="submit" disabled={pending}>
              {pending && <IconLoader2 className="size-4 animate-spin" />}
              {t("提交并发起审批")}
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
