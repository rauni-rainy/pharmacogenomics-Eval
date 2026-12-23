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
    gene: z.string().nullable(), source: citation.nullable(),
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
