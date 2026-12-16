// ClinicSlot CI/CD pipeline
//
// The quick checks go first (lint, security scan, unit tests) so a bad change
// fails fast. Nothing gets packaged, put in a docker image or archived unless
// everything before it passed - if a stage fails the rest show as skipped.
//
// I'm running Jenkins on Windows so it uses bat, but it falls back to sh on Linux.

def runCmd(String command) {
    if (isUnix()) {
        sh command
    } else {
        bat command
    }
}

def capture(String command) {
    if (isUnix()) {
        return sh(returnStdout: true, script: command).trim()
    }
    // '@' stops cmd echoing the command into the captured output
    return bat(returnStdout: true, script: "@${command}").trim()
}

def runIgnoringErrors(String command) {
    if (isUnix()) {
        sh(returnStatus: true, script: command)
    } else {
        bat(returnStatus: true, script: command)
    }
}

pipeline {
    agent any

    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '30'))
        timeout(time: 30, unit: 'MINUTES')
    }

    // No pollSCM trigger here. The multibranch job already scans GitHub every
    // minute and starts builds itself - having both built every push twice (DEF-006)

    parameters {
        booleanParam(name: 'PROMOTE_TO_STAGING', defaultValue: false,
                     description: 'After a green build, ask for approval and promote this image to staging')
    }

    environment {
        PYTHON = 'python'
        IMAGE_NAME = 'clinicslot'
        COVERAGE_MIN = '90'
    }

    stages {
        stage('Checkout') {
            steps {
                script {
                    def scmVars = checkout scm
                    env.GIT_COMMIT = scmVars.GIT_COMMIT
                    env.GIT_BRANCH = scmVars.GIT_BRANCH ?: 'unknown'
                    env.SHORT_COMMIT = env.GIT_COMMIT.take(7)
                }
                echo "Building ${env.GIT_BRANCH} at commit ${env.GIT_COMMIT}"
                writeFile file: 'reports/.keep', text: ''
            }
        }

        stage('Setup Environment') {
            steps {
                script {
                    env.VENV_PY = isUnix() ? '.venv/bin/python' : '.venv\\Scripts\\python.exe'
                }
                runCmd "${env.PYTHON} -m venv .venv"
                runCmd "${env.VENV_PY} -m pip install --disable-pip-version-check -q -r requirements-dev.txt"
                runCmd "${env.VENV_PY} --version"
                script {
                    env.APP_VERSION = capture("${env.VENV_PY} -c \"from src.version import APP_VERSION; print(APP_VERSION)\"")
                    // tag by commit, not build number - every branch has its own build #1, #2...
                    // so build-number tags got overwritten by other branches (DEF-005)
                    env.IMAGE_TAG = "${env.APP_VERSION}-${env.SHORT_COMMIT}"
                }
                echo "App version ${env.APP_VERSION}, image will be ${env.IMAGE_NAME}:${env.IMAGE_TAG}"
            }
        }

        stage('Lint') {
            steps {
                runCmd "${env.VENV_PY} -m ruff check src tests scripts"
            }
        }

        stage('Security Scan') {
            steps {
                // save the full report for the build, then the real check -
                // any medium or high finding fails the build (like practical 11)
                runCmd "${env.VENV_PY} -m bandit -r src scripts -f json -o reports/bandit.json --exit-zero -q"
                runCmd "${env.VENV_PY} -m bandit -r src scripts -ll"
            }
        }

        stage('Unit Tests') {
            steps {
                runCmd "${env.VENV_PY} -m coverage run -m pytest tests/unit -v --junitxml=reports/unit-tests.xml"
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'reports/unit-tests.xml'
                }
            }
        }

        stage('Integration & Regression Tests') {
            steps {
                runCmd "${env.VENV_PY} -m coverage run --append -m pytest tests/integration tests/regression -v --junitxml=reports/integration-tests.xml"
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'reports/integration-tests.xml'
                }
            }
        }

        stage('Coverage Gate') {
            steps {
                // even if every test passed, not enough coverage still blocks
                // the release (lecture 5 - tests observe, gates decide)
                runCmd "${env.VENV_PY} -m coverage xml -o reports/coverage.xml"
                runCmd "${env.VENV_PY} -m coverage html -d reports/coverage-html"
                runCmd "${env.VENV_PY} -m coverage report --fail-under=${env.COVERAGE_MIN}"
            }
        }

        stage('Package Release') {
            steps {
                runCmd "${env.VENV_PY} scripts/build_release.py"
            }
        }

        stage('Verify Release') {
            steps {
                runCmd "${env.VENV_PY} scripts/verify_release.py"
            }
        }

        stage('Docker Build') {
            steps {
                runCmd "docker build --build-arg APP_VERSION=${env.APP_VERSION} --build-arg GIT_COMMIT=${env.GIT_COMMIT} -t ${env.IMAGE_NAME}:${env.IMAGE_TAG} ."
                script {
                    // only main should move 'latest', feature branches shouldn't
                    if (env.BRANCH_NAME == 'main') {
                        runCmd "docker tag ${env.IMAGE_NAME}:${env.IMAGE_TAG} ${env.IMAGE_NAME}:latest"
                    }
                }
                runCmd "docker image ls ${env.IMAGE_NAME}"
            }
        }

        stage('Container Smoke Test') {
            steps {
                script {
                    def cli = "clinicslot-cli-${env.BUILD_NUMBER}"
                    def api = "clinicslot-api-${env.BUILD_NUMBER}"
                    def image = "${env.IMAGE_NAME}:${env.IMAGE_TAG}"
                    // 1) run the tests inside the image to check it works on its own
                    runCmd "docker run --rm ${image} python -m pytest -q"
                    // 2) run the CLI demo, keep the container so I can grab its logs
                    runIgnoringErrors "docker rm -f ${cli}"
                    runCmd "docker run --name ${cli} ${image} python -m src.cli --input data/sample_requests.json --now 2027-01-11T08:00"
                    runCmd "docker logs ${cli} > reports/container-run.log 2>&1"
                    runCmd "docker rm ${cli}"
                    def logText = readFile('reports/container-run.log')
                    echo logText
                    if (!logText.contains('event=run_summary')) {
                        error('Container ran but did not log a run summary')
                    }
                    // 3) start the API (the image's normal command) on a random local
                    //    port and call it like a real client would
                    runIgnoringErrors "docker rm -f ${api}"
                    runCmd "docker run -d --name ${api} -p 127.0.0.1::8000 ${image}"
                    try {
                        def port = capture("docker port ${api} 8000").readLines()[0].tokenize(':').last()
                        runCmd "${env.VENV_PY} scripts/smoke_test_api.py http://127.0.0.1:${port}"
                    } finally {
                        runIgnoringErrors "docker logs ${api} > reports/api-container.log 2>&1"
                        runIgnoringErrors "docker rm -f ${api}"
                    }
                }
            }
        }

        stage('Archive Release') {
            steps {
                archiveArtifacts artifacts: 'dist/*.zip, dist/build-info.txt', fingerprint: true
                script {
                    currentBuild.description = "v${env.APP_VERSION} | ${env.IMAGE_NAME}:${env.IMAGE_TAG} | ${env.SHORT_COMMIT}"
                }
            }
        }

        stage('Promote to Staging') {
            when {
                expression { return params.PROMOTE_TO_STAGING }
            }
            steps {
                input message: "Promote ${env.IMAGE_NAME}:${env.IMAGE_TAG} to STAGING?", ok: 'Promote'
                script {
                    // keep whatever was in staging before, so I can roll back to it
                    runIgnoringErrors "docker tag ${env.IMAGE_NAME}:staging ${env.IMAGE_NAME}:staging-previous"
                }
                // same image that passed, just staging settings (build once, promote)
                runCmd "docker tag ${env.IMAGE_NAME}:${env.IMAGE_TAG} ${env.IMAGE_NAME}:staging"
                runCmd "docker run --rm -e CLINIC_ENV=staging -e FEATURE_SATURDAY_CLINIC=true ${env.IMAGE_NAME}:staging python -m src.cli --input data/sample_requests.json --now 2027-01-11T08:00"
            }
        }
    }

    post {
        always {
            archiveArtifacts artifacts: 'reports/**', allowEmptyArchive: true
        }
        success {
            echo "Build ${env.BUILD_NUMBER} passed every gate: release ${env.APP_VERSION} archived, image ${env.IMAGE_NAME}:${env.IMAGE_TAG} built."
        }
        failure {
            echo 'Build FAILED - open Stage View, find the first red stage and read its console output. Nothing after it was packaged or released.'
        }
    }
}
