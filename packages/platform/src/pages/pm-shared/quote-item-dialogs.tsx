/*报价行的「加行 / 改行」两个弹窗 —— 报入与报出共用一份。
 *
 * 只认 props，不 import 任何 `pm-*` 的 `api.ts`：取数与缓存失效归各页
 * （两页的 query key 前缀不同，混用会把对方的列表刷掉），
 * 这里只负责表单、校验和「提交动作」，提交函数由调用方注入。
 *
 * 三条和主数据相关的约定（对着后端 `quote_service.add_item` 写的）：
 *
 * 1. **选了材料 / 工作量就不让人改名称规格**。后端在 `material_id` 有值时
 *    一律用主数据覆盖 `name_snapshot` / `spec_snapshot` / `brand_snapshot` / `unit`，
 *    body 里那几个字段**根本不读**。做成可编辑输入框 = 让人改完发现没生效。
 *    所以这里是「只读带出 + 只填数量和两列价」。
 * 2. **两列价留空 = 用主数据的报入价**（后端 `material_unit_price or 材料.in_price` /
 *    `labor_unit_price or 工作量.in_price`，另一列按 0 计），
 *    所以 placeholder 直接显示那个值，不是空着让人猜。
 * 3. 改行发的是**差量**：`null` 在后端是「不改」，不是「置空」——
 *    全量回传会把没动过的字段也写一遍，报出单还会因为
 *    价格列表没变而不留痕（这条是对的），但一旦有人往后端加「改了就写历史」
 *    的字段，全量回传就会凭空造假记录。见 `quote-item-types.ts` 的注释。
 *
 * 🔴 **综合价（`unit_price`）与金额（`amount`）是后端算的**（材料 + 人工），
 * 这里的两个 body 都不带它们 —— 类型上就没有这两个字段，别在后端覆盖之前
 * 自己拼一个传过去。
 */
import * as React from "react"
import { useTranslation } from "react-i18next"
import { Link } from "@tanstack/react-router"
import { useQuery } from "@tanstack/react-query"
import { zodResolver } from "@hookform/resolvers/zod"
import { useForm } from "react-hook-form"
import { z } from "zod"
import { IconLoader2 } from "@tabler/icons-react"

import { Button } from "@admin/ui/components/button"
import { Combobox, type ComboboxOption } from "@admin/ui/components/combobox"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@admin/ui/components/dialog"
import { Input } from "@admin/ui/components/input"
import { QueryError } from "@admin/ui/components/query-error"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@admin/ui/components/select"
import { ToggleGroup, ToggleGroupItem } from "@admin/ui/components/toggle-group"

import { materialsQuery, type Material } from "../materials/api"
import { workItemsQuery, type WorkItem } from "../pm-work/api"
import { useFieldError } from "../_shared/form-error"
import { FormField } from "../_shared/form-fields"
import {
  combinedPriceText,
  decimalText,
  pricePatch,
  type AddQuoteItemBody,
  type Decimalish,
  type QuoteItemRecord,
  type UpdateQuoteItemBody,
} from "./quote-item-types"

/** 加行的三种来源 */
type AddMode = "material" | "work" | "manual"

/**
 * 改行弹窗里「类型」下拉的三个选项。
 *
 * 🔴 第三个是 `NONE` 而不是 `""`：`Select` 的 value 为空串时和「没选」长得像
 * （Base UI 会当成无值、显示占位符），拿它当选项容易在视觉上分不出来。
 * 提交时才映射成后端要的空串（见 `submit` 里那段差量）。
 */
type EditType = "MATERIAL" | "WORK" | "NONE"

/** 后端下发的 `item_type` → 下拉的取值（null / 空 / 未知一律算待确认） */
function toEditType(value: string | null | undefined): EditType {
  return value === "MATERIAL" || value === "WORK" ? value : "NONE"
}

/** 数量 / 两列价（材料单价、人工单价）的输入闸门（后端是 `Decimal`，空串会 422，所以空 = 不传） */
const DECIMAL = /^-?\d+(\.\d+)?$/

/** 一行里所有「是 Decimal」的输入框 —— 综合价 / 金额不在这里，它们由后端算 */
type DecimalValues = { qty: string; material_unit_price: string; labor_unit_price: string }

const DECIMAL_KEYS = ["qty", "material_unit_price", "labor_unit_price"] as const

function checkDecimal(
  v: DecimalValues,
  ctx: { addIssue: (issue: { code: "custom"; path: string[]; message: string }) => void },
) {
  for (const key of DECIMAL_KEYS) {
    const s = v[key].trim()
    if (s && !DECIMAL.test(s)) ctx.addIssue({ code: "custom", path: [key], message: "请输入数字" })
  }
}

const addSchema = z
  .object({
    mode: z.enum(["material", "work", "manual"]),
    material_id: z.string(),
    work_item_id: z.string(),
    name: z.string(),
    spec: z.string(),
    brand: z.string(),
    unit: z.string(),
    qty: z.string(),
    material_unit_price: z.string(),
    labor_unit_price: z.string(),
  })
  .superRefine((v, ctx) => {
    if (v.mode === "material" && !v.material_id) {
      ctx.addIssue({ code: "custom", path: ["material_id"], message: "请选择材料" })
    }
    if (v.mode === "work" && !v.work_item_id) {
      ctx.addIssue({ code: "custom", path: ["work_item_id"], message: "请选择工作量" })
    }
    if (v.mode === "manual" && !v.name.trim()) {
      ctx.addIssue({ code: "custom", path: ["name"], message: "请填写名称" })
    }
    checkDecimal(v, ctx)
  })
type AddValues = z.infer<typeof addSchema>

const editSchema = z
  .object({
    item_type: z.enum(["MATERIAL", "WORK", "NONE"]),
    name: z.string(),
    spec: z.string(),
    brand: z.string(),
    unit: z.string(),
    qty: z.string(),
    material_unit_price: z.string(),
    labor_unit_price: z.string(),
  })
  .superRefine((v, ctx) => {
    if (!v.name.trim()) ctx.addIssue({ code: "custom", path: ["name"], message: "请填写名称" })
    checkDecimal(v, ctx)
  })
type EditValues = z.infer<typeof editSchema>

const EMPTY_ADD: AddValues = {
  mode: "material",
  material_id: "",
  work_item_id: "",
  name: "",
  spec: "",
  brand: "",
  unit: "",
  qty: "",
  material_unit_price: "",
  labor_unit_price: "",
}

/**
 * 只把填了的数量 / 两列价放进 body。
 *
 * 空 = 交给后端：材料行 `material_unit_price` 回落材料报入价、工作量行
 * `labor_unit_price` 回落工作量报入价，另一列按 0。**综合价不在这里**（后端算）。
 */
function numPatch(
  v: DecimalValues,
): Pick<AddQuoteItemBody, "qty" | "material_unit_price" | "labor_unit_price"> {
  const out: Pick<AddQuoteItemBody, "qty" | "material_unit_price" | "labor_unit_price"> = {}
  const qty = v.qty.trim()
  const material = v.material_unit_price.trim()
  const labor = v.labor_unit_price.trim()
  if (qty) out.qty = qty
  if (material) out.material_unit_price = material
  if (labor) out.labor_unit_price = labor
  return out
}

/** 材料 / 工作量主数据下拉的选项：`编号 · 名称`，右侧补一列品牌与单位 */
function materialOption(m: Material): ComboboxOption {
  return {
    value: m.id,
    label: m.code ? `${m.code} · ${m.name_cn}` : m.name_cn,
    hint: [m.brand, m.unit].filter(Boolean).join(" / ") || undefined,
  }
}

function workOption(w: WorkItem): ComboboxOption {
  return {
    value: w.id,
    label: w.code ? `${w.code} · ${w.name_cn}` : w.name_cn,
    hint: [w.discipline, w.unit].filter(Boolean).join(" / ") || undefined,
  }
}

/** 主数据带出的只读摘要（名称 / 规格 / 品牌 / 单位 / 报入价） */
function PickedCard({ rows }: { rows: [string, string][] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-4 gap-y-1 rounded-md border bg-muted/40 px-3 py-2 text-xs sm:grid-cols-2">
      {rows.map(([label, value]) => (
        <div key={label} className="flex min-w-0 gap-1">
          <dt className="shrink-0 text-muted-foreground">{label}</dt>
          <dd className="min-w-0 truncate" title={value}>
            {value}
          </dd>
        </div>
      ))}
    </dl>
  )
}

/**
 * 加行弹窗。三种来源在同一个表单里切换（材料 / 工作量 / 纯手动）。
 *
 * `onSubmit` 由调用方接自己的 mutation —— 抛错就在这里内联显示（后端的
 * 「材料不存在」「SENT 后锁定」这类原因要原样给用户看，不能只弹一个通用 toast）。
 */
export function AddQuoteItemDialog({
  open,
  onOpenChange,
  onSubmit,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  onSubmit: (body: AddQuoteItemBody) => Promise<unknown>
}) {
  const { t } = useTranslation()
  const fe = useFieldError()
  const form = useForm<AddValues>({ resolver: zodResolver(addSchema) as never, defaultValues: EMPTY_ADD })
  const [pending, setPending] = React.useState(false)
  const [err, setErr] = React.useState<string | null>(null)

  const mode = form.watch("mode")
  const materialId = form.watch("material_id")
  const workItemId = form.watch("work_item_id")

  // 换模式 / 重开都从头来（上一次的报错和残留的选中项不能带过来）
  React.useEffect(() => {
    if (!open) return
    form.reset(EMPTY_ADD)
    setErr(null)
    setPending(false)
  }, [open, form])

  const materials = useQuery({
    ...materialsQuery({ page: 1, size: 200, active: true }),
    enabled: open && mode === "material",
  })
  const workItems = useQuery({
    ...workItemsQuery({ page: 1, size: 200, active: true }),
    enabled: open && mode === "work",
  })

  const materialOptions = React.useMemo<ComboboxOption[]>(
    () => (materials.data?.items ?? []).map(materialOption),
    [materials.data],
  )
  const workOptions = React.useMemo<ComboboxOption[]>(
    () => (workItems.data?.items ?? []).map(workOption),
    [workItems.data],
  )

  const pickedMaterial = (materials.data?.items ?? []).find((m) => m.id === materialId)
  const pickedWork = (workItems.data?.items ?? []).find((w) => w.id === workItemId)

  /**
   * 两列价各自的 placeholder = **留空时会回落成什么**（后端语义，不是猜的）：
   *
   * | 模式 | 材料单价 | 人工单价 |
   * |---|---|---|
   * | 选材料 | 留空 = 材料报入价 | 留空 = 0（后端 `labor` 为 None，`_sum_unit_price` 按 0 加） |
   * | 选工作量 | 留空 = 0 | 留空 = 工作量报入价 |
   * | 纯手动 | 留空 = 不填（两列都空 → 综合价为空，金额也算不出来） |
   */
  const fallbackPrice = (price: Decimalish) =>
    t("留空 = {{price}}", { price: decimalText(price) || "—" })
  const materialPlaceholder =
    mode === "material"
      ? pickedMaterial
        ? fallbackPrice(pickedMaterial.in_price)
        : t("留空 = 报入价")
      : mode === "work"
        ? t("留空 = 0")
        : t("留空 = 不填")
  const laborPlaceholder =
    mode === "work"
      ? pickedWork
        ? fallbackPrice(pickedWork.in_price)
        : t("留空 = 报入价")
      : mode === "material"
        ? t("留空 = 0")
        : t("留空 = 不填")

  const errs = form.formState.errors

  const submit = form.handleSubmit(async (v) => {
    setErr(null)
    let body: AddQuoteItemBody
    if (v.mode === "material") {
      body = { item_type: "MATERIAL", material_id: v.material_id, ...numPatch(v) }
    } else if (v.mode === "work") {
      body = { item_type: "WORK", work_item_id: v.work_item_id, ...numPatch(v) }
    } else {
      body = {
        name: v.name.trim(),
        spec: v.spec.trim(),
        brand: v.brand.trim(),
        unit: v.unit.trim(),
        ...numPatch(v),
      }
    }
    setPending(true)
    try {
      await onSubmit(body)
      onOpenChange(false)
    } catch (e) {
      setErr(e instanceof Error ? e.message : t("保存失败"))
    } finally {
      setPending(false)
    }
  })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg" data-testid="quote-item-add">
        <DialogHeader>
          <DialogTitle>{t("加报价行")}</DialogTitle>
          <DialogDescription>
            {t("选材料 / 工作量时，名称、规格、单位由主数据带出；纯手动只记这里填的内容。")}
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={submit} className="flex flex-col gap-4">
          <ToggleGroup
            value={[mode]}
            onValueChange={(v) => {
              if (!v.length) return
              form.setValue("mode", v[0] as AddMode, { shouldDirty: true })
            }}
            variant="outline"
            size="sm"
            spacing={0}
          >
            <ToggleGroupItem value="material" className="h-8 text-xs" data-testid="quote-item-mode-material">
              {t("选材料")}
            </ToggleGroupItem>
            <ToggleGroupItem value="work" className="h-8 text-xs" data-testid="quote-item-mode-work">
              {t("选工作量")}
            </ToggleGroupItem>
            <ToggleGroupItem value="manual" className="h-8 text-xs" data-testid="quote-item-mode-manual">
              {t("纯手动")}
            </ToggleGroupItem>
          </ToggleGroup>

          {mode === "material" ? (
            <>
              <FormField label={t("材料")} error={fe(errs.material_id?.message)} required>
                <Combobox
                  value={materialId || null}
                  onValueChange={(v) => form.setValue("material_id", v ?? "", { shouldDirty: true })}
                  options={materialOptions}
                  placeholder={t("按编号 / 名称筛选")}
                  searchPlaceholder={t("搜索编号 / 名称")}
                  emptyText={t("没有匹配的材料")}
                  data-testid="quote-item-material-picker"
                />
              </FormField>
              {materials.isError ? (
                <QueryError error={materials.error} onRetry={() => void materials.refetch()} />
              ) : materials.isPending ? (
                <p className="text-xs text-muted-foreground">{t("加载中…")}</p>
              ) : materialOptions.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  {t("没有启用的材料主数据，先去「材料管理」维护，或改用纯手动。")}{" "}
                  <Link to="/project/pm/materials" className="text-primary hover:underline">
                    {t("材料管理")}
                  </Link>
                </p>
              ) : pickedMaterial ? (
                <PickedCard
                  rows={[
                    [t("编号"), pickedMaterial.code || "—"],
                    [t("规格"), pickedMaterial.spec || "—"],
                    [t("品牌"), pickedMaterial.brand || "—"],
                    [t("单位"), pickedMaterial.unit || "—"],
                  ]}
                />
              ) : null}
            </>
          ) : null}

          {mode === "work" ? (
            <>
              <FormField label={t("工作量")} error={fe(errs.work_item_id?.message)} required>
                <Combobox
                  value={workItemId || null}
                  onValueChange={(v) => form.setValue("work_item_id", v ?? "", { shouldDirty: true })}
                  options={workOptions}
                  placeholder={t("按编号 / 名称筛选")}
                  searchPlaceholder={t("搜索编号 / 名称")}
                  emptyText={t("没有匹配的工作量")}
                  data-testid="quote-item-work-picker"
                />
              </FormField>
              {workItems.isError ? (
                <QueryError error={workItems.error} onRetry={() => void workItems.refetch()} />
              ) : workItems.isPending ? (
                <p className="text-xs text-muted-foreground">{t("加载中…")}</p>
              ) : workOptions.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  {t("没有启用的工作量主数据，先去「工作量」维护，或改用纯手动。")}{" "}
                  <Link to="/project/pm/work-items" className="text-primary hover:underline">
                    {t("工作量")}
                  </Link>
                </p>
              ) : pickedWork ? (
                <PickedCard
                  rows={[
                    [t("编号"), pickedWork.code || "—"],
                    [t("专业"), pickedWork.discipline || "—"],
                    [t("单位"), pickedWork.unit || "—"],
                    [t("楼栋"), pickedWork.dc || "—"],
                  ]}
                />
              ) : null}
            </>
          ) : null}

          {mode === "manual" ? (
            <>
              <FormField label={t("名称")} error={fe(errs.name?.message)} required>
                <Input {...form.register("name")} autoComplete="off" placeholder={t("这一行的名称")} />
              </FormField>
              <div className="grid gap-4 sm:grid-cols-2">
                <FormField label={t("规格")} error={fe(errs.spec?.message)}>
                  <Input {...form.register("spec")} autoComplete="off" />
                </FormField>
                <FormField label={t("品牌")} error={fe(errs.brand?.message)}>
                  <Input {...form.register("brand")} autoComplete="off" />
                </FormField>
              </div>
              <FormField label={t("单位")} error={fe(errs.unit?.message)}>
                <Input {...form.register("unit")} autoComplete="off" placeholder="m / pcs / 套…" />
              </FormField>
            </>
          ) : null}

          <FormField label={t("数量")} error={fe(errs.qty?.message)}>
            <Input
              {...form.register("qty")}
              inputMode="decimal"
              autoComplete="off"
              placeholder={t("留空 = 不填")}
              data-testid="quote-item-add-qty"
            />
          </FormField>

          {/* 两列价：留空的那一列按占位提示的回落值算（材料行回落材料报入价、工作量行回落
              工作量报入价、另一列按 0），综合价由后端相加 —— 这里没有「单价」输入框 */}
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField label={t("材料单价")} error={fe(errs.material_unit_price?.message)}>
              <Input
                {...form.register("material_unit_price")}
                inputMode="decimal"
                autoComplete="off"
                placeholder={materialPlaceholder}
                data-testid="quote-item-add-material-price"
              />
            </FormField>
            <FormField label={t("人工单价")} error={fe(errs.labor_unit_price?.message)}>
              <Input
                {...form.register("labor_unit_price")}
                inputMode="decimal"
                autoComplete="off"
                placeholder={laborPlaceholder}
                data-testid="quote-item-add-labor-price"
              />
            </FormField>
          </div>

          {err ? (
            <p className="text-sm text-destructive" data-testid="quote-item-add-error">
              {err}
            </p>
          ) : null}

          <DialogFooter>
            <DialogClose render={<Button variant="outline" type="button" />}>{t("取消")}</DialogClose>
            <Button type="submit" disabled={pending} data-testid="quote-item-add-submit">
              {pending && <IconLoader2 className="size-4 animate-spin" />}
              {t("添加")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

/**
 * 改行弹窗。类型 / 名称 / 规格 / 品牌 / 单位 / 数量 / **材料单价 + 人工单价**（+ 只读的综合单价）。
 *
 * 「类型」是**独立字段**：这里名称 / 规格 / 单位都是可编辑的（和加行弹窗那种
 * 「选了主数据就只读」不是一回事），改类型只管这一行归到材料还是工作量，
 * 不覆盖任何快照、也不换已关联的主数据 —— 选「待确认」才由后端清掉关联。
 * 见 `quote-item-types.ts` 里 `UpdateQuoteItemBody.item_type` 的说明。
 *
 * 综合单价是 `form.watch` 现算的**只读展示**（材料 + 人工，两位小数），只给人核对，
 * 不进 body —— 后端会自己重算并覆盖。两列价各自只在「真的变了」才发差量。
 *
 * 报出单多一句 `priceHint`（改价会写价格历史并标「已改价」）—— 那是报出独有的，
 * 由调用方决定要不要给，这个组件不判断单据方向。
 */
export function EditQuoteItemDialog({
  open,
  onOpenChange,
  item,
  priceHint,
  onSubmit,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  item: QuoteItemRecord | null
  /** 价格区下方常驻说明（报出单：改价留痕） */
  priceHint?: string
  onSubmit: (body: UpdateQuoteItemBody) => Promise<unknown>
}) {
  const { t } = useTranslation()
  const fe = useFieldError()
  const form = useForm<EditValues>({ resolver: zodResolver(editSchema) as never, defaultValues: emptyEdit() })
  const [pending, setPending] = React.useState(false)
  const [err, setErr] = React.useState<string | null>(null)

  React.useEffect(() => {
    if (!open) return
    setErr(null)
    setPending(false)
    form.reset(
      item
        ? {
            item_type: toEditType(item.item_type),
            name: item.name_snapshot,
            spec: item.spec_snapshot ?? "",
            brand: item.brand_snapshot ?? "",
            unit: item.unit ?? "",
            qty: decimalText(item.qty),
            material_unit_price: decimalText(item.material_unit_price),
            labor_unit_price: decimalText(item.labor_unit_price),
          }
        : emptyEdit(),
    )
  }, [open, item, form])

  const errs = form.formState.errors

  /**
   * 「类型」下拉的关闭态标签 —— `Select` 的 `items` 是关闭态唯一标签源，
   * 所以要在渲染处映射，且 `useMemo` 的 deps 必须带 `t`（否则会话内切语言不重算）。
   */
  const typeItems = React.useMemo<Record<EditType, string>>(
    () => ({ MATERIAL: t("材料"), WORK: t("工作量"), NONE: t("待确认") }),
    [t],
  )
  const typeValue = form.watch("item_type")

  // 综合单价：只读现算（材料 + 人工），两列都空就画「—」——和后端「都空返回 None」一致
  const materialText = form.watch("material_unit_price")
  const laborText = form.watch("labor_unit_price")
  const combinedText = React.useMemo(
    () => combinedPriceText(materialText, laborText, 2),
    [materialText, laborText],
  )

  const submit = form.handleSubmit(async (v) => {
    if (!item) return
    setErr(null)
    const patch: UpdateQuoteItemBody = {}
    const name = v.name.trim()
    const spec = v.spec.trim()
    const brand = v.brand.trim()
    const unit = v.unit.trim()
    const qty = v.qty.trim()
    // 差量：`null = 不改`，只有真的变了才发（清空可选字段发空串，那是后端能表达的「清掉」）
    //
    // 「待确认」发的是**空串**不是 null：后端把 `item_type is None` 当「不改」，
    // 发 null 等于这个下拉白选。空串同时是「改成待确认 → 清掉 material_id /
    // work_item_id」的触发条件（`quote-item-types.ts` 里有同一段说明）。
    if (toEditType(v.item_type) !== toEditType(item.item_type)) {
      patch.item_type = v.item_type === "NONE" ? "" : v.item_type
    }
    if (name !== item.name_snapshot) patch.name = name
    if (spec !== (item.spec_snapshot ?? "")) patch.spec = spec
    if (brand !== (item.brand_snapshot ?? "")) patch.brand = brand
    if (unit !== (item.unit ?? "")) patch.unit = unit
    if (qty && qty !== decimalText(item.qty)) patch.qty = qty
    // 两列价走同一个差量函数（空 / 没变 = 不传；综合价不在里面，后端算）
    Object.assign(
      patch,
      pricePatch(
        { material: v.material_unit_price, labor: v.labor_unit_price },
        { material: item.material_unit_price, labor: item.labor_unit_price },
      ),
    )
    if (Object.keys(patch).length === 0) {
      onOpenChange(false)
      return
    }
    setPending(true)
    try {
      await onSubmit(patch)
      onOpenChange(false)
    } catch (e) {
      setErr(e instanceof Error ? e.message : t("保存失败"))
    } finally {
      setPending(false)
    }
  })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg" data-testid="quote-item-edit">
        <DialogHeader>
          <DialogTitle>{t("编辑报价行")}</DialogTitle>
          <DialogDescription>
            {item?.code_snapshot
              ? t("{{code}} · 改的是这一行的快照，不动主数据。", { code: item.code_snapshot })
              : t("改的是这一行的快照，不动主数据。")}
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={submit} className="flex flex-col gap-4">
          <FormField
            label={t("类型")}
            error={fe(errs.item_type?.message)}
            hint={t("只改归属，不换已关联的主数据；选「待确认」会清空这一行的材料 / 工作量关联。")}
          >
            <Select
              value={typeValue}
              items={typeItems}
              onValueChange={(v) =>
                form.setValue("item_type", (v ?? "NONE") as EditType, { shouldDirty: true })
              }
            >
              <SelectTrigger className="w-full" data-testid="quote-item-edit-type">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {(Object.keys(typeItems) as EditType[]).map((value) => (
                  <SelectItem key={value} value={value}>
                    {typeItems[value]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </FormField>
          <FormField label={t("名称")} error={fe(errs.name?.message)} required>
            <Input {...form.register("name")} autoComplete="off" />
          </FormField>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField label={t("规格")} error={fe(errs.spec?.message)}>
              <Input {...form.register("spec")} autoComplete="off" />
            </FormField>
            <FormField label={t("品牌")} error={fe(errs.brand?.message)}>
              <Input {...form.register("brand")} autoComplete="off" />
            </FormField>
          </div>
          <FormField label={t("单位")} error={fe(errs.unit?.message)}>
            <Input {...form.register("unit")} autoComplete="off" />
          </FormField>
          <FormField label={t("数量")} error={fe(errs.qty?.message)}>
            <Input {...form.register("qty")} inputMode="decimal" autoComplete="off" data-testid="quote-item-edit-qty" />
          </FormField>

          {/* 两列价可编辑；综合单价只读现算（后端会重算并覆盖，所以它不进 body） */}
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField label={t("材料单价")} error={fe(errs.material_unit_price?.message)}>
              <Input
                {...form.register("material_unit_price")}
                inputMode="decimal"
                autoComplete="off"
                placeholder={t("留空 = 不填")}
                data-testid="quote-item-edit-material-price"
              />
            </FormField>
            <FormField label={t("人工单价")} error={fe(errs.labor_unit_price?.message)}>
              <Input
                {...form.register("labor_unit_price")}
                inputMode="decimal"
                autoComplete="off"
                placeholder={t("留空 = 不填")}
                data-testid="quote-item-edit-labor-price"
              />
            </FormField>
          </div>
          <div
            className="flex items-center justify-between gap-2 rounded-md border bg-muted/40 px-3 py-2 text-sm"
            data-testid="quote-item-edit-combined"
          >
            <span className="text-muted-foreground">
              {t("综合单价")}
              <span className="ms-1 text-xs">{t("材料 + 人工，后端计算")}</span>
            </span>
            <span className="font-medium tabular-nums">
              {combinedText === null ? <span className="text-muted-foreground">—</span> : combinedText}
            </span>
          </div>
          {priceHint ? <p className="text-xs text-muted-foreground">{priceHint}</p> : null}

          {err ? (
            <p className="text-sm text-destructive" data-testid="quote-item-edit-error">
              {err}
            </p>
          ) : null}

          <DialogFooter>
            <DialogClose render={<Button variant="outline" type="button" />}>{t("取消")}</DialogClose>
            <Button type="submit" disabled={pending} data-testid="quote-item-edit-submit">
              {pending && <IconLoader2 className="size-4 animate-spin" />}
              {t("保存")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function emptyEdit(): EditValues {
  return {
    item_type: "NONE",
    name: "",
    spec: "",
    brand: "",
    unit: "",
    qty: "",
    material_unit_price: "",
    labor_unit_price: "",
  }
}
