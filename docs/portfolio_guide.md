# Resume and GitHub portfolio guide

## Suggested GitHub repository

`payment-qa-lab`

Repository description: Risk-based payment API testing portfolio using Python, pytest, SQLite, Postman and GitHub Actions.

Use this as a personal learning project, not employment or client work. After you run the suite, understand the design and customize the project, you can accurately describe what you implemented and verified. Do not claim production financial-system testing, real-gateway integration, PCI certification or company experience.

## Resume entry

**Risk-Based Payment API Testing | Personal Project**  
Python · pytest · REST API · Postman · SQLite · GitHub Actions

- Implemented a risk-based test plan and traceability matrix linking 46 automated test cases to nine identified payment-workflow risks.
- Validated payment amount boundaries, merchant isolation, idempotency, gateway outcome reconciliation and partial/full refunds, including concurrent retry and restart scenarios.
- Built a pytest regression suite achieving 91.37% measured statement coverage and a risk-coverage gate; configured GitHub Actions to run smoke/regression suites and publish test evidence.

The numbers reflect the supplied local baseline. Run it yourself and update the figures if your repository results change. Replace “configured” with “executed in GitHub Actions” only after checking a successful remote workflow run.

## Upload to your GitHub account

1. Extract the downloaded ZIP and open your terminal in the `payment-qa-lab` folder.
2. Follow README quick start and run tests. Review the code and make a meaningful improvement.
3. On GitHub, create a new empty repository named `payment-qa-lab`. Choose public only if you're comfortable publishing the code. Do not initialize it with another README.
4. Run the commands below; substitute your own username.

```bash
git init
git add .
git commit -m "Add risk-based payment QA portfolio"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/payment-qa-lab.git
git push -u origin main
```

Use your own normal GitHub authentication method; do not commit passwords or access tokens. If Git asks for identity, set your preferred `user.name` and `user.email` locally. Confirm the repo's Actions tab shows a successful workflow and download the artifacts for review. No repository is created or pushed by this package.

## How to explain it in an interview

“I built a local payment sandbox and started by defining risks, then scored each risk by likelihood and impact. Duplicate payments, refunds, auth isolation and gateway ambiguity received the highest priority. I linked each automated case to a risk, designed boundary/negative and concurrency tests, and added CI gates using actual JUnit outcomes. The simulator uses a pending state rather than treating an uncertain outcome as a decline, uses integer amounts to avoid rounding problems, and guards refund balances using a database transaction. I also practiced writing a defect report by seeding a known refund bug and proving that my regression found it.”

### Questions to practice

1. Why use integer minor units instead of floats?
2. Why is retrying with the same idempotency key safer than submitting a new order?
3. Why do HTTP 201 and business status DECLINED coexist?
4. How does merchant isolation prevent unauthorized access?
5. Why do refund validation and insertion need a transaction?
6. Why is 100% linked-risk coverage different from zero risk?
7. How would you replace the simulator with a real gateway sandbox and add UI, performance and webhook tests?
