/*测试发信抽屉（react-hook-form + zod）*/
import * as React from "react"
import { useTranslation } from "react-i18next"
import { useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { z } from "zod"
import { useQuery } from "@tanstack/react-query"
import { IconLoader2 } from "@tabler/icons-react"

import { Button } from "@admin/ui/components/button"
import { Input } from "@admin/ui/components/input"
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
import { toast } from "@admin/ui/components/toast"

import { ApiError } from "../../api-client/errors"
import { meQuery } from "../../auth/queries"
import { useFieldError } from "../_shared/form-error"
import { FormField } from "../_shared/form-fields"
import { useSendTestMail } from "./api"

const schema = z.object({
  to_addrs: z.string().trim().min(1, "请输入收件邮箱"),
  subject: z.string().max(256),
  content: z.string(),
})
type Values = z.infer<typeof schema>

const EMPTY: Values = { to_addrs: "", subject: "", content: "" }

export function TestMailSheet({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
}) {
  const { t } = useTranslation()
  const fe = useFieldError()
  const send = useSendTestMail()
  const [err, setErr] = React.useState<string | null>(null)
  const form = useForm<Values>({
    resolver: zodResolver(schema) as never,
    defaultValues: EMPTY,
  })

  /** 收件人默认填当前登录用户邮箱；找不到就留空让用户填 */
  const meEmail = useQuery(meQuery).data?.email ?? ""

  React.useEffect(() => {
    if (!open) return
    setErr(null)
    form.reset({ to_addrs: meEmail, subject: "", content: "" })
  }, [open, meEmail, form])

  const errs = form.formState.errors

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="data-[side=right]:sm:max-w-xl">
        <SheetHeader>
          <SheetTitle>{t("测试发信")}</SheetTitle>
          <SheetDescription>
            {t("往收件邮箱发一封测试邮件，验证发件配置是否就绪。发送结果会写进邮件日志。")}
          </SheetDescription>
        </SheetHeader>

        <form
          onSubmit={form.handleSubmit(async (v) => {
            setErr(null)
            try {
              await send.mutateAsync({
                toAddrs: v.to_addrs.trim(),
                subject: v.subject.trim() || undefined,
                content: v.content.trim() || undefined,
              })
              toast.success(t("测试邮件已发送"))
              onOpenChange(false)
            } catch (e) {
              // 🔴 展示后端 400 的 msg 原文（如「未配置发件密码（EMAIL_PASSWORD）…」），不笼统
              setErr(e instanceof ApiError ? e.message : t("发送失败"))
            }
          })}
          className="flex flex-1 flex-col overflow-hidden"
        >
          <div className="flex flex-1 flex-col gap-4 overflow-y-auto px-4 py-2">
            <FormField label={t("收件人")} error={fe(errs.to_addrs?.message)} required>
              <Input
                {...form.register("to_addrs")}
                autoComplete="off"
                placeholder="多个收件人用英文逗号分隔"
              />
            </FormField>

            <FormField label={t("主题")} error={fe(errs.subject?.message)}>
              <Input
                {...form.register("subject")}
                autoComplete="off"
                placeholder={t("可空，默认「BKK03 邮件测试」")}
              />
            </FormField>

            <FormField label={t("正文")} error={fe(errs.content?.message)}>
              <Textarea rows={5} {...form.register("content")} />
            </FormField>

            {err && <p className="text-sm text-destructive">{err}</p>}
          </div>

          <SheetFooter>
            <Button type="submit" disabled={send.isPending}>
              {send.isPending && <IconLoader2 className="size-4 animate-spin" />}
              {t("发送")}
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
