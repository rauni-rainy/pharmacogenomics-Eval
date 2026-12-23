import { z } from "zod";

const citation = z.string().regex(/^https:\/\/pmc\.ncbi\.nlm\.nih\.gov\/articles\/PMC\d+\/$/);
export const samples = z.object({
  uploads_enabled: z.boolean(),
  samples: z.array(z.object({
    sample_key: z.string().regex(/^[a-z_]+$/), display_name: z.string(), description: z.string(),
  })),
});
export const gene = z.object({
  gene: z.string(), status: z.enum(["panel_pattern", "indeterminate", "coverage_only"]),
  diplotype: z.string().nullable(), phenotype: z.string().nullable(), explanation: z.string(),
  source: citation.nullable(),
  observations: z.array(z.object({
    rsid: z.string(), position: z.string(), ref: z.string(), alt: z.string(),
    genotype: z.string().nullable(), state: z.string(),
  })),
});
export const report = z.object({
  status: z.literal("complete"), version: z.literal("panel-2.0"), summary: z.string(),
  title: z.string(), sample_key: z.string().nullable(), limitation: z.string(),
  file_type: z.enum(["vcf","23andme"]), observed: z.number(), required: z.number(),
  gene_results: z.array(gene).min(1),
  comparisons: z.array(z.object({
    gene: z.string(), rsid: z.string(), allele: z.string(), label: z.string(), source: citation,
    cohorts: z.array(z.object({
      id: z.string(), label: z.string(), cohort_size: z.number(), frequency: z.number().min(0).max(1),
    })).min(1),
  })).min(1),
});
export const lookup = z.object({
  items: z.array(z.object({
    query: z.string(), state: z.enum(["unsupported","insufficient_evidence","reference_only"]),
    gene: z.string().nullable(), source: citation.nullable(), drug:z.string().optional(), coverage:z.string().optional(),
  })).min(1), message: z.string(),
});
export type Report = z.infer<typeof report>;
export type Gene = z.infer<typeof gene>;

export async function request<T>(path: string, schema: z.ZodType<T>, init?: RequestInit): Promise<T> {
  const res = await fetch("/api/" + path, {cache:"no-store", ...init});
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "The API is unavailable.");
  }
  const result = schema.safeParse(await res.json());
  if (!result.success) throw new Error("Unexpected response. Check the API version.");
  return result.data;
}
export function message(e: unknown) {
  return e instanceof Error ? e.message : "Request failed. Try again.";
}

export const catalog = z.object({
  release:z.string(), digest:z.string().length(64), storage:z.enum(["postgres","bundled"]),
  topics:z.array(z.object({
    drug:z.string(), genes:z.array(z.string()), markers:z.array(z.string()).min(1),
    category:z.string(), source:citation,
  })).min(1),
});
const count = z.number().int().nonnegative();
export const review = z.object({
  release:z.string(), digest:z.string().length(64), drug:z.string(), scope:z.string(),
  context:z.string(), limit:z.string(), source:citation, citation:z.string(),
  group_source:citation, group_citation:z.string(), sample:z.string().nullable(),
  status:z.enum(["inventory_only","incomplete","unresolved","example_pattern","coverage_only"]),
  included:count, total:count, observed:count.nullable(), outside_topic:count, duplicates:count,
  sites:z.array(z.object({
    rsid:z.string(), gene:z.string(), ref:z.string(), alt:z.string(), position:z.string(),
    state:z.string(), genotype:z.string().nullable(),
    comparison:report.shape.comparisons.element.nullable(),
    groups:z.array(z.object({
      label:z.string(),ref:count,het:count,alt:count,people:count,copies:count,
      denominator:count,frequency:z.number().min(0).max(1),
    })),
  })).min(1),
  patterns:z.array(z.object({gene:z.string(),pattern:z.string(),phenotype:z.string()})),
  warning:z.string(),
});
export type Review = z.infer<typeof review>;
export type Catalog = z.infer<typeof catalog>;
export type Samples = z.infer<typeof samples>;
