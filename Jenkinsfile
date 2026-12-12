// Month-end AP reconciliation pipeline
//  1. Prove the rules still work (unit tests + planted-defect test)
//  2. Run the reconciliation on the latest extracts
//  3. Publish the Excel workbook and Markdown report; fail if ERROR records are found
pipeline {
    agent any

    parameters {
        string(name: 'AS_OF', defaultValue: '2026-11-30', description: 'Aging / period-end date (YYYY-MM-DD)')
        string(name: 'INPUT_DIR', defaultValue: 'data/input', description: 'Folder with the four CSV extracts')
        booleanParam(name: 'FAIL_ON_ERROR', defaultValue: false, description: 'Fail the build if ERROR-level records exist')
    }

    options {
        timestamps()
        timeout(time: 15, unit: 'MINUTES')
    }

    stages {
        stage('Set up Python') {
            steps {
                sh 'python3 -m venv .venv && . .venv/bin/activate && pip install -q -r requirements.txt'
            }
        }
        stage('Test the rules') {
            steps {
                sh '. .venv/bin/activate && mkdir -p reports && pytest --junitxml=reports/pytest.xml'
            }
        }
        stage('Run reconciliation') {
            steps {
                script {
                    def failFlag = params.FAIL_ON_ERROR ? '--fail-on-error' : ''
                    sh ". .venv/bin/activate && python -m recon.cli --input ${params.INPUT_DIR} --as-of ${params.AS_OF} --out reports ${failFlag}"
                }
            }
        }
    }

    post {
        always {
            junit allowEmptyResults: true, testResults: 'reports/pytest.xml'
            archiveArtifacts allowEmptyArchive: true, artifacts: 'reports/**'
        }
    }
}
