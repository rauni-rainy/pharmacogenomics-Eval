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
    print("Fetching Ancestry Informative Markers (AIMs) from 1000 Genomes...")
    
    try:
        run_command("docker --version")
    except Exception:
        print("Docker is required. Please install and start Docker Desktop.")
        sys.exit(1)

    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    output_dir = os.path.join(project_root, "apps", "api", "data", "sample_vcfs")
    os.makedirs(output_dir, exist_ok=True)
    
    base_url = "https://ftp.1000genomes.ebi.ac.uk/vol1/ftp/data_collections/1000G_2504_high_coverage/working/20201028_3202_raw_GT_with_annot/20201028_CCDG_14151_B01_GRM_WGS_2020-08-05_{}.recalibrated_variants.vcf.gz"

    bash_script = ["set -e"]
    
    # SLC24A5 rs1426654 on chr15:48426484 and extra region 15:28000000-28220000
    # Note: 1000 Genomes high-coverage VCFs use "chr" prefix for contigs in tabix usually, 
    # but we'll use "chr15" and "chr5" to be safe based on our previous success.
    url_chr15 = base_url.format("chr15")
    bash_script.append(f"echo 'Downloading chr15 AIMs...'")
    bash_script.append(f"tabix -h {url_chr15} chr15:48426484-48426484 chr15:28000000-28220000 > /data/temp_chr15_aims.vcf")
    bash_script.append(f"bcftools view -s HG01880 /data/temp_chr15_aims.vcf > /data/HG01880_aims_chr15.vcf")
    bash_script.append(f"rm /data/temp_chr15_aims.vcf")
    
    # SLC45A2 rs16891982 on chr5:33951693
    url_chr5 = base_url.format("chr5")
    bash_script.append(f"echo 'Downloading chr5 AIMs...'")
    bash_script.append(f"tabix -h {url_chr5} chr5:33951693-33951693 > /data/temp_chr5_aims.vcf")
    bash_script.append(f"bcftools view -s HG01880 /data/temp_chr5_aims.vcf > /data/HG01880_aims_chr5.vcf")
    bash_script.append(f"rm /data/temp_chr5_aims.vcf")
    
    # Combine with the all PGx VCF we generated earlier instead of just cyp2c19
    final_vcf = "/data/HG01880_with_aims.vcf"
    bash_script.append(f"echo 'Concatenating PGx and AIMs chromosomes into {final_vcf}...'")
    # We concat HG01880_all_pgx.vcf with the new AIMs
    bash_script.append(f"bcftools concat /data/HG01880_all_pgx.vcf /data/HG01880_aims_chr15.vcf /data/HG01880_aims_chr5.vcf > {final_vcf}")
    bash_script.append(f"echo 'Cleaning up intermediate VCFs...'")
    bash_script.append(f"rm /data/HG01880_aims_chr15.vcf /data/HG01880_aims_chr5.vcf")

    bash_cmd = " && ".join(bash_script)

    docker_cmd = (
        f'docker run --rm -v "{output_dir}:/data" '
        'quay.io/biocontainers/bcftools:1.17--h3cc50cf_1 bash -c "'
        f'{bash_cmd}"'
    )
    
    run_command(docker_cmd)
    
    print("\nSuccess!")
    print(f"Real South Asian sample with AIMs saved to: {os.path.join(output_dir, 'HG01880_with_aims.vcf')}")

if __name__ == "__main__":
    main()
