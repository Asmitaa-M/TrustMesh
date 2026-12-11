require("@nomicfoundation/hardhat-ethers");
require("@nomicfoundation/hardhat-chai-matchers");
const path = require("path");
require("dotenv").config({ path: path.join(__dirname, "..", ".env"), quiet: true });
const { subtask } = require("hardhat/config");
const { TASK_COMPILE_SOLIDITY_GET_SOLC_BUILD } = require("hardhat/builtin-tasks/task-names");

// Use the bundled solc-js (npm package) so compilation works offline and in
// sandboxes where binaries.soliditylang.org is unreachable. This is the same
// compiler, just the Emscripten build.
subtask(TASK_COMPILE_SOLIDITY_GET_SOLC_BUILD, async (args, hre, runSuper) => {
  if (args.solcVersion === "0.8.24") {
    const compilerPath = require.resolve("solc/soljson.js");
    return {
      compilerPath,
      isSolcJs: true,
      version: args.solcVersion,
      longVersion: require("solc").version(),
    };
  }
  return runSuper();
});

module.exports = {
  solidity: {
    version: "0.8.24",
    settings: { optimizer: { enabled: true, runs: 200 }, evmVersion: "paris" },
  },
  networks: {
    hardhat: { chainId: 31337 },
    localhost: { url: "http://127.0.0.1:8545", chainId: 31337 },
    testnode: { url: "http://127.0.0.1:8546", chainId: 31337 }, // used by backend pytest (separate node)
    ...(process.env.AMOY_RPC_URL && process.env.DEPLOYER_PRIVATE_KEY
      ? { amoy: { url: process.env.AMOY_RPC_URL, chainId: 80002, accounts: [process.env.DEPLOYER_PRIVATE_KEY] } }
      : {}),
  },
  paths: { sources: "./contracts", tests: "./test", cache: "./cache", artifacts: "./artifacts" },
};
