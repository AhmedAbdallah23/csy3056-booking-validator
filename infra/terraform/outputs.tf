output "environment_files" {
  description = "Generated env file for each environment"
  value       = { for name, file in local_file.env_config : name => abspath(file.filename) }
}

output "docker_run_commands" {
  description = "How to start the same image in each environment"
  value = {
    for name in keys(var.environments) :
    name => "docker run --rm --env-file envs/${name}.env clinicslot:latest"
  }
}
