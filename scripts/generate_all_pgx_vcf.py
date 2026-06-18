import subprocess
import os
import sys

def run_command(cmd, cwd=None):
    print(f"Running: {cmd}")
    result = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error executing command: {cmd}")
        print(f"Stdout: {result.stdout}")
        print(f"Stderr: {result.stderr}")
        sys.exit(1)
    return result.stdout

def main():
    print("Fetching exact PGx variants from 1000 Genomes...")
    
    try:
        run_command("docker --version")
    except Exception:
        print("Docker is required. Please install and start Docker Desktop.")
        sys.exit(1)

    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    output_dir = os.path.join(project_root, "apps", "api", "data", "sample_vcfs")
    os.makedirs(output_dir, exist_ok=True)
    
    print(f"Output directory: {output_dir}")

    # Exact coordinates for the variants
    regions = {
        "chr10": [
            "chr10:94781859-94781859", "chr10:94780653-94780653", "chr10:94761900-94761900", 
            "chr10:94762706-94762706", "chr10:94775416-94775416", "chr10:94942290-94942290", 
            "chr10:94981296-94981296"
        ],
        "chr8": [
            "chr8:18400194-18400194", "chr8:18400285-18400285", "chr8:18400344-18400344", 
            "chr8:18400484-18400484", "chr8:18400593-18400593", "chr8:18400806-18400806", 
            "chr8:18400860-18400860"
        ],
        "chr6": [
            "chr6:30978371-30978371", "chr6:18143724-18143724", "chr6:18130687-18130687", 
            "chr6:18138997-18138997"
        ],
        "chr22": [
            "chr22:42128945-42128945", "chr22:42129084-42129084", "chr22:42127941-42127941", 
            "chr22:42126611-42126611", "chr22:42129770-42129770", "chr22:42130761-42130761"
        ],
        "chr16": ["chr16:31096368-31096368"],
        "chr12": ["chr12:21178615-21178615"]
    }

    base_url = "https://ftp.1000genomes.ebi.ac.uk/vol1/ftp/data_collections/1000G_2504_high_coverage/working/20201028_3202_raw_GT_with_annot/20201028_CCDG_14151_B01_GRM_WGS_2020-08-05_{}.recalibrated_variants.vcf.gz"

    bash_script = ["set -e"]
    vcf_files = []

    for chrom, rois in regions.items():
        url = base_url.format(chrom)
        roi_str = " ".join(rois)
        temp_vcf = f"/data/temp_{chrom}_all.vcf"
        hg_vcf = f"/data/HG01880_{chrom}.vcf"
        vcf_files.append(hg_vcf)
        
        bash_script.append(f"echo 'Downloading {chrom} exact variants...'")
        bash_script.append(f"tabix -h {url} {roi_str} > {temp_vcf}")
        bash_script.append(f"echo 'Filtering {chrom} to HG01880...'")
        bash_script.append(f"bcftools view -s HG01880 {temp_vcf} > {hg_vcf}")
        bash_script.append(f"rm {temp_vcf}")

    final_vcf = "/data/HG01880_all_pgx.vcf"
    bash_script.append(f"echo 'Concatenating all chromosomes into {final_vcf}...'")
    bash_script.append(f"bcftools concat {' '.join(vcf_files)} > {final_vcf}")
    bash_script.append(f"echo 'Cleaning up intermediate VCFs...'")
    bash_script.append(f"rm {' '.join(vcf_files)}")

    bash_cmd = " && ".join(bash_script)

    docker_cmd = (
        f'docker run --rm -v "{output_dir}:/data" '
        'quay.io/biocontainers/bcftools:1.17--h3cc50cf_1 bash -c "'
        f'{bash_cmd}"'
    )
    
    run_command(docker_cmd)
    
    print("\nSuccess!")
    print(f"Real South Asian sample (HG01880) saved to: {os.path.join(output_dir, 'HG01880_all_pgx.vcf')}")

if __name__ == "__main__":
    main()
