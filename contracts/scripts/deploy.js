// Deploys AgentRegistry, PermissionManager, AuditRegistry and writes
// deployments/<network>.json plus ABIs to deployments/abis/.
const hre = require("hardhat");
const fs = require("fs");
const path = require("path");

async function main() {
  const { ethers, network, artifacts } = hre;
  const signers = await ethers.getSigners();
  const deployer = signers[0];
  // Audit recorder = the backend relayer. Defaults to deployer; override with AUDIT_RECORDER_ADDRESS.
  const recorder = process.env.AUDIT_RECORDER_ADDRESS || deployer.address;

  console.log(`Network: ${network.name} (chainId ${network.config.chainId})`);
  console.log(`Deployer: ${deployer.address}`);

  const registry = await (await ethers.getContractFactory("AgentRegistry")).deploy();
  await registry.waitForDeployment();
  const perms = await (await ethers.getContractFactory("PermissionManager")).deploy(await registry.getAddress());
  await perms.waitForDeployment();
  const audit = await (await ethers.getContractFactory("AuditRegistry")).deploy(recorder);
  await audit.waitForDeployment();

  const deployment = {
    network: network.name,
    chainId: Number(network.config.chainId),
    deployedAt: new Date().toISOString(),
    deployer: deployer.address,
    auditRecorder: recorder,
    contracts: {
      AgentRegistry: await registry.getAddress(),
      PermissionManager: await perms.getAddress(),
      AuditRegistry: await audit.getAddress(),
    },
  };

  const outDir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(path.join(outDir, "abis"), { recursive: true });
  fs.writeFileSync(path.join(outDir, `${network.name}.json`), JSON.stringify(deployment, null, 2));
  for (const name of Object.keys(deployment.contracts)) {
    const art = await artifacts.readArtifact(name);
    fs.writeFileSync(path.join(outDir, "abis", `${name}.json`), JSON.stringify({ contractName: name, abi: art.abi }, null, 2));
  }
  console.log(JSON.stringify(deployment, null, 2));
}

main().catch((e) => { console.error(e); process.exit(1); });
