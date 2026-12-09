/*由报入单生成报出单（GenerateOutSheet）：选一张已确认的 IN 单 → 生成 OUT（1:1 + 加价率）*/
import * as React from "react"
import { useTranslation } from "react-i18next"
import { useQuery } from "@tanstack/react-query"
import { IconLoader2 } from "@tabler/icons-react"

import { Button } from "@admin/ui/components/button"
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
import { quotesQuery, useGenerateOut, type Quote } from "./api"

export function GenerateOutSheet({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const generate = useGenerateOut()
  const [inId, setInId] = React.useState<string>("")
  const [err, setErr] = React.useState<string | null>(null)

  const inQuery = useQuery(quotesQuery({ page: 1, size: 100, direction: "IN", status: "CONFIRMED" }))
  const candidates = (inQuery.data?.items ?? []).filter((q: Quote) => q.direction === "IN")

  React.useEffect(() => {
    if (open) {
      setInId("")
      setErr(null)
    }
  }, [open])

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="data-[side=right]:sm:max-w-xl">
        <SheetHeader>
          <SheetTitle>{t("由报入单生成报出单")}</SheetTitle>
          <SheetDescription>
            {t("选一张已确认的报入单，1:1 生成报出单（编号走 QTN 序列）。报出价 = 报入价 ×（1 + 加价率），加价率按材料类别 / 工作量专业在参数配置（组 PM）里设，未配置按 0%。")}
          </SheetDescription>
        </SheetHeader>

        <div className="flex flex-1 flex-col gap-4 overflow-y-auto px-4 py-2">
          <div>
            <label className="mb-1 block text-sm font-medium">{t("报入单")}</label>
            <Select value={inId || undefined} onValueChange={(v) => setInId(v ?? "")}>
              <SelectTrigger className="w-full">
                <SelectValue placeholder={t("选择已确认的报入单…")} />
              </SelectTrigger>
              <SelectContent>
                {candidates.map((q) => (
                  <SelectItem key={q.id} value={q.id}>
                    {q.quote_no}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {inQuery.isPending ? <p className="mt-2 text-xs text-muted-foreground">{t("加载报入单…")}</p> : null}
            {candidates.length === 0 && !inQuery.isPending ? (
              <p className="mt-2 text-xs text-muted-foreground">{t("没有已确认的报入单")}</p>
            ) : null}
          </div>

          {err && <p className="text-sm text-destructive">{err}</p>}
        </div>

        <SheetFooter>
          <Button
            type="button"
            disabled={!inId || generate.isPending}
            onClick={async () => {
              setErr(null)
              try {
                await generate.mutateAsync(inId)
                onOpenChange(false)
              } catch (e) {
                setErr(e instanceof ApiError ? e.message : t("生成失败"))
              }
            }}
          >
            {generate.isPending && <IconLoader2 className="size-4 animate-spin" />}
            {t("生成")}
          </Button>
          <SheetClose render={<Button variant="outline" type="button" />}>{t("取消")}</SheetClose>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  )
}
