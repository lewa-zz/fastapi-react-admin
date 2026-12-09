/*页面本体：预览面板 + 只读序列表
 *
 * M1 占位页（arch 口径：不 404 即可），M2 由 reacter 按前端规范重做。
 * 刻意不用 DataTable / QueryBar：30 行固定、无增删改、无分页 —— 那套机器在这里是
 * 三倍的代码换零收益。
 */
import * as React from "react"
import { useQuery } from "@tanstack/react-query"
import { IconRefresh } from "@tabler/icons-react"

import { Badge } from "@admin/ui/components/badge"
import { Button } from "@admin/ui/components/button"
import { QueryError } from "@admin/ui/components/query-error"
import { Skeleton } from "@admin/ui/components/skeleton"

import { PageHeader } from "../../shell/page-header"
import { docSeqListQuery, docSeqNextQuery, type DocSeq } from "./api"

const DCS = ["DC1", "DC2", "DC3", "DC4", "DC5"]
const PACKS = [
  { value: "MAIN", label: "主楼" },
  { value: "FITOUT", label: "FITOUT" },
]
const KINDS = [
  { value: "AUT", label: "授权" },
  { value: "QIN", label: "询价" },
  { value: "QTN", label: "报价" },
]

/** 原生 select 的统一样式（M1 占位；UI kit 的 Select 是三段式 Radix，这里不值得） */
const SELECT_CLS =
  "h-9 rounded-md border border-input bg-transparent px-2 text-sm shadow-xs outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-sm text-muted-foreground">{label}</span>
      {children}
    </div>
  )
}

export function PmDocSeqPage() {
  const listQuery = useQuery(docSeqListQuery())

  const [dc, setDc] = React.useState("DC1")
  const [pack, setPack] = React.useState("MAIN")
  const [docType, setDocType] = React.useState("AUT")
  const nextQuery = useQuery(docSeqNextQuery({ dc, pack, doc_type: docType }))

  const rows = listQuery.data?.items ?? []

  return (
    <>
      <PageHeader
        title="单据编号"
        description="BKK03 项目单据编号序列：按 楼栋 × 标段 × 单据类型 各一套计数器。号在创建单据时分配，这一页只读。"
      />

      <section className="mb-6 rounded-lg border p-4">
        <div className="mb-3 flex flex-wrap items-end gap-3">
          <Row label="楼栋">
            <select className={SELECT_CLS} value={dc} onChange={(e) => setDc(e.target.value)}>
              {DCS.map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
          </Row>
          <Row label="标段">
            <select className={SELECT_CLS} value={pack} onChange={(e) => setPack(e.target.value)}>
              {PACKS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </Row>
          <Row label="单据类型">
            <select className={SELECT_CLS} value={docType} onChange={(e) => setDocType(e.target.value)}>
              {KINDS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </Row>
          <Button variant="outline" size="sm" onClick={() => nextQuery.refetch()} disabled={nextQuery.isFetching}>
            <IconRefresh className={nextQuery.isFetching ? "size-4 animate-spin" : "size-4"} />
            刷新预览
          </Button>
        </div>

        <div className="flex items-baseline gap-3">
          <span className="text-sm text-muted-foreground">下一个编号</span>
          {nextQuery.isPending ? (
            <Skeleton className="h-7 w-56" />
          ) : nextQuery.isError ? (
            <span className="text-sm text-destructive">预览失败，检查网络或权限</span>
          ) : (
            <span className="font-mono text-lg font-semibold tracking-tight">{nextQuery.data?.number}</span>
          )}
        </div>
        <p className="mt-2 text-xs text-muted-foreground">
          预览不消耗号 —— 真正的号在创建单据时由后端在同一事务里分配，所以这里显示的号可能被别人先用掉。
        </p>
      </section>

      {listQuery.isError ? (
        <QueryError error={listQuery.error} onRetry={() => listQuery.refetch()} />
      ) : listQuery.isPending ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-9 w-full" />
          ))}
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm">
            <thead className="border-b bg-muted/40 text-left">
              <tr>
                {["楼栋", "标段", "单据类型", "编号前缀", "下一个号", "创建时间"].map((h) => (
                  <th key={h} className="px-3 py-2 font-medium text-muted-foreground">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r: DocSeq) => (
                <tr key={`${r.project}-${r.dc}-${r.pack}-${r.doc_type}`} className="border-b last:border-0">
                  <td className="px-3 py-2">{r.dc}</td>
                  <td className="px-3 py-2">
                    {r.pack === "FITOUT" ? <Badge variant="secondary">FITOUT</Badge> : <Badge variant="outline">主楼</Badge>}
                  </td>
                  <td className="px-3 py-2">{KINDS.find((k) => k.value === r.doc_type)?.label ?? r.doc_type}</td>
                  <td className="px-3 py-2 font-mono text-xs">{r.prefix}</td>
                  <td className="px-3 py-2 font-mono">{String(r.next_val).padStart(3, "0")}</td>
                  <td className="px-3 py-2 text-muted-foreground">{r.created_time.slice(0, 10)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
