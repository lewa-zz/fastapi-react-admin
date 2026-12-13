/*材料详情抽屉：基本信息 + 价格变动 Tab（M2）*/
import { useTranslation } from "react-i18next"
import { useQuery } from "@tanstack/react-query"
import { IconRefresh } from "@tabler/icons-react"

import { formatDateTime } from "@admin/i18n"
import { Button } from "@admin/ui/components/button"
import { Descriptions, DescriptionItem } from "@admin/ui/components/descriptions"
import { QueryError } from "@admin/ui/components/query-error"
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@admin/ui/components/sheet"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@admin/ui/components/tabs"

import { Can } from "../../auth/can"
import { EmptyCell } from "../_shared/cells"
import { DetailIdRow, DetailSection } from "../_shared/detail-sheet"
import {
  materialPricesQuery,
  toNumber,
  type Material,
  type MaterialPriceHistory,
} from "./api"

const AMOUNT_FMT = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
})

/** 金额 / 数量统一走 `toNumber`，null / 无权限（后端返 null）→ `—` */
function Amount({ value }: { value: number | string | null }) {
  const n = toNumber(value)
  if (n === null) return <EmptyCell />
  return <span className="tabular-nums">{AMOUNT_FMT.format(n)}</span>
}

/** 价格字段的中文标签 */
const FIELD_LABEL: Record<string, string> = {
  market_price: "市场价",
  in_price: "报入单价",
  out_price: "报出价",
  price: "合同单价",
}

/** 来源类型的中文标签 */
const SOURCE_LABEL: Record<string, string> = {
  QUOTE: "报价",
  SUBCON: "分包",
  MARKET: "市场",
  CONTRACT: "合同",
  MANUAL: "手工",
}

function PriceHistoryTable({ rows }: { rows: MaterialPriceHistory[] }) {
  const { t } = useTranslation()
  if (rows.length === 0) {
    return <p className="py-6 text-center text-sm text-muted-foreground">{t("还没有价格变动记录")}</p>
  }
  return (
    <div className="overflow-x-auto rounded-md border">
      <table className="w-full text-sm">
        <thead className="border-b bg-muted/40 text-left">
          <tr>
            {[t("字段"), t("改前"), t("改后"), t("来源"), t("单号"), t("操作人"), t("时间")].map((h) => (
              <th key={h} className="px-3 py-2 font-medium text-muted-foreground">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className="border-b last:border-0">
              <td className="px-3 py-2 whitespace-nowrap">{t(FIELD_LABEL[r.field] ?? r.field)}</td>
              <td className="px-3 py-2 text-end">
                <Amount value={r.old_value} />
              </td>
              <td className="px-3 py-2 text-end">
                <Amount value={r.new_value} />
              </td>
              <td className="px-3 py-2 whitespace-nowrap">
                {t(SOURCE_LABEL[r.source_type] ?? r.source_type)}
              </td>
              <td className="px-3 py-2 font-mono text-xs">{r.source_no ?? "—"}</td>
              <td className="px-3 py-2 whitespace-nowrap">{r.operator_name ?? "—"}</td>
              <td className="px-3 py-2 whitespace-nowrap text-muted-foreground">
                {formatDateTime(r.created_time)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function MaterialDetailSheet({
  open,
  onOpenChange,
  material,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  material: Material | null
}) {
  const { t } = useTranslation()
  const pricesQuery = useQuery(materialPricesQuery(material?.id ?? ""))

  if (!material) {
    return (
      <Sheet open={open} onOpenChange={onOpenChange}>
        <SheetContent />
      </Sheet>
    )
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="data-[side=right]:sm:max-w-2xl">
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2">
            <span>{material.name_cn || material.name_en}</span>
            {material.code ? (
              <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-muted-foreground">
                {material.code}
              </span>
            ) : null}
          </SheetTitle>
          <SheetDescription>{t("材料详情与价格变动历史。价格字段需要「查看价格」权限。")}</SheetDescription>
        </SheetHeader>

        <div className="flex flex-1 flex-col gap-5 overflow-y-auto px-4 py-2" data-testid="material-detail">
          <Tabs defaultValue="basic">
            <TabsList>
              <TabsTrigger value="basic">{t("基本信息")}</TabsTrigger>
              <Can perm="pm:price:view" fallback={null}>
                <TabsTrigger value="prices">{t("价格变动")}</TabsTrigger>
              </Can>
            </TabsList>

            <TabsContent value="basic" className="mt-4">
              <DetailSection title={t("标识")}>
                <DetailIdRow label={t("材料 ID")} value={material.id} labelWidth="w-20" />
                <Descriptions columns={2}>
                  <DescriptionItem label={t("材料编号")} value={material.code ?? "—"} mono />
                  <DescriptionItem label={t("价格来源")} value={material.price_source ?? "—"} />
                  <DescriptionItem label={t("类型")} value={material.kind} />
                  <DescriptionItem label={t("类别")} value={material.category} />
                  <DescriptionItem label={t("来源 Excel 行 ID")} value={material.source_id ?? "—"} />
                </Descriptions>
              </DetailSection>

              <DetailSection title={t("描述")}>
                <Descriptions columns={1}>
                  <DescriptionItem label={t("英文名")} value={material.name_en || "—"} />
                  <DescriptionItem label={t("型号")} value={material.model ?? "—"} />
                  <DescriptionItem label={t("品牌")} value={material.brand ?? "—"} />
                  <DescriptionItem label={t("规格")} value={material.spec || "—"} />
                </Descriptions>
              </DetailSection>

              <DetailSection title={t("价格与数量")}>
                <Descriptions columns={2}>
                  <DescriptionItem
                    label={t("数量")}
                    value={material.qty === null ? "—" : String(material.qty)}
                    mono
                  />
                  <DescriptionItem label={t("单位")} value={material.unit} />
                  <DescriptionItem
                    label={t("合同单价")}
                    value={material.price === null ? "—" : toNumber(material.price)?.toFixed(4) ?? "—"}
                    mono
                  />
                  <DescriptionItem
                    label={t("合同合价")}
                    value={
                      material.contract_price === null
                        ? "—"
                        : toNumber(material.contract_price)?.toFixed(4) ?? "—"
                    }
                    mono
                  />
                  <DescriptionItem
                    label={t("报入单价")}
                    value={material.in_price === null ? "—" : toNumber(material.in_price)?.toFixed(4) ?? "—"}
                    mono
                  />
                  <DescriptionItem
                    label={t("报出价")}
                    value={material.out_price === null ? "—" : toNumber(material.out_price)?.toFixed(4) ?? "—"}
                    mono
                  />
                  <DescriptionItem
                    label={t("市场价")}
                    value={
                      material.market_price === null
                        ? "—"
                        : toNumber(material.market_price)?.toFixed(4) ?? "—"
                    }
                    mono
                  />
                  <DescriptionItem label={t("币种")} value={material.currency} />
                  <DescriptionItem label={t("来源")} value={material.source ?? "—"} />
                  <DescriptionItem label={t("备注")} value={material.memo ?? "—"} />
                  <DescriptionItem label={t("创建时间")} value={formatDateTime(material.created_time)} />
                </Descriptions>
              </DetailSection>
            </TabsContent>

            <TabsContent value="prices" className="mt-4">
              <Can perm="pm:price:view" fallback={null}>
                <div className="mb-2 flex justify-end">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => pricesQuery.refetch()}
                    disabled={pricesQuery.isFetching}
                  >
                    <IconRefresh className={pricesQuery.isFetching ? "size-4 animate-spin" : "size-4"} />
                    {t("刷新")}
                  </Button>
                </div>
                {pricesQuery.isError ? (
                  <QueryError error={pricesQuery.error} onRetry={() => pricesQuery.refetch()} />
                ) : pricesQuery.isPending ? (
                  <p className="py-6 text-center text-sm text-muted-foreground">{t("加载中…")}</p>
                ) : (
                  <PriceHistoryTable rows={pricesQuery.data ?? []} />
                )}
              </Can>
            </TabsContent>
          </Tabs>
        </div>

        <SheetFooter>
          <SheetClose render={<Button variant="outline" type="button" />}>{t("关闭")}</SheetClose>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  )
}

/**
 * 抽取锚点 —— **永不调用**，只为让抽取器看见字面量。
 *
 * 本文件的这些标签表 —— `FIELD_LABEL` / `SOURCE_LABEL` 这两张表 —— 值都是中文原文，
 * 渲染处用 `t(常量[x])` 翻（同 `_shared/status.tsx` 的 `STATUS_META`）。
 * 但抽取器与 `i18n:check` 只认**字符串字面量**，静态分析看不进 `t(变量)`，
 * 所以在这里再列一遍。加新文案时记得同步，否则 `pnpm i18n:check` 不会提醒漏翻。
 */
export function _i18nExtractionAnchors(t: (k: string) => string) {
  return [
    t("市场价"), t("报入单价"), t("报出价"),
    t("合同单价"), t("报价"), t("分包"),
    t("市场"), t("合同"), t("手工"),
  ]
}
