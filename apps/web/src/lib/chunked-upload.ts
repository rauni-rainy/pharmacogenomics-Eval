import { request } from "./api";
import { z } from "zod";

const PART = 5 * 1024 * 1024;

export async function upload(file: File, key: string, signal: AbortSignal, progress: (value: number) => void) {
  if (!file.size || file.size > 32 * 1024 * 1024) throw new Error("Choose a nonempty file up to 32 MiB.");
  const count = Math.ceil(file.size / PART);
  const {uploadSessionId: id} = await request("upload/init", z.object({uploadSessionId: z.uuid()}), {
    method:"POST", headers:{Authorization:"Bearer " + key, "Content-Type":"application/json"},
    body:JSON.stringify({fileSize:file.size, totalChunks:count}), signal,
  });
  try {
    for (let i=0; i<count; i++) {
      const data = file.slice(i*PART,(i+1)*PART);
      await request("upload/chunk/" + id + "/" + i, z.object({chunkIndex:z.literal(i)}),
        {method:"PUT",body:data,signal});
      progress(Math.min((i+1)*PART,file.size) / file.size);
    }
    await request("upload/finalize", z.object({session_id:z.literal(id),status:z.literal("complete")}), {
      method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({uploadSessionId:id}),signal,
    });
    return id;
  } catch (error) {
    await fetch("/api/upload/" + id, {method:"DELETE",signal:AbortSignal.timeout(3000)}).catch(() => {});
    throw error;
  }
}
