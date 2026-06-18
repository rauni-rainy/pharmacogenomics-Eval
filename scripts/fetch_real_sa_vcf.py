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
    print("Fetching real South Asian genome segment for CYP2C19 (chr10) from 1000 Genomes...")
    
    # Check if Docker is available
    try:
        run_command("docker --version")
    except Exception:
        print("Docker is required to run bcftools/tabix on Windows without WSL. Please install and start Docker Desktop.")
        sys.exit(1)

    # Use the existing apps/api/data/sample_vcfs directory
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    output_dir = os.path.join(project_root, "apps", "api", "data", "sample_vcfs")
    os.makedirs(output_dir, exist_ok=True)
    
    print(f"Output directory: {output_dir}")

    # Docker command to run tabix and bcftools
    # We mount the output_dir to /data in the container
    docker_cmd = (
        f'docker run --rm -v "{output_dir}:/data" '
        'quay.io/biocontainers/bcftools:1.17--h3cc50cf_1 bash -c "'
        'echo \'Downloading CYP2C19 region for all 3202 individuals using tabix...\' && '
        'tabix -h '
        'https://ftp.1000genomes.ebi.ac.uk/vol1/ftp/data_collections/1000G_2504_high_coverage/working/20201028_3202_raw_GT_with_annot/20201028_CCDG_14151_B01_GRM_WGS_2020-08-05_chr10.recalibrated_variants.vcf.gz '
        '10:94000000-95000000 > /data/cyp2c19_region_all_samples.vcf && '
        'echo \'Filtering to just South Asian individual HG01880 (GIH)..\' && '
        'bcftools view -s HG01880 /data/cyp2c19_region_all_samples.vcf > /data/HG01880_cyp2c19.vcf && '
        'echo \'Cleaning up huge intermediate VCF...\' && '
        'rm /data/cyp2c19_region_all_samples.vcf"'
    )
    
    run_command(docker_cmd)
    
    print("\nSuccess!")
    print(f"Real South Asian sample (HG01880) saved to: {os.path.join(output_dir, 'HG01880_cyp2c19.vcf')}")
    print("You can now test this real-world VCF in the Prakriti PGx upload portal!")

if __name__ == "__main__":
    main()
