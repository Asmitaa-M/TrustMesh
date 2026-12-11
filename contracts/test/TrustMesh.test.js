const { expect } = require("chai");
const { ethers } = require("hardhat");
const { time } = require("@nomicfoundation/hardhat-network-helpers");

const id = (s) => ethers.id(s); // keccak256 of string -> bytes32
const SEARCH = 1, READ = 2, COMPARE = 4, BOOK = 8, PAY = 16, DATA = 32;

describe("TrustMesh contracts", function () {
  let registry, perms, audit, owner, other, backend;
  const agentId = id("agent:personal-booking");
  const permId = id("perm:1");

  beforeEach(async () => {
    [owner, other, backend] = await ethers.getSigners();
    registry = await (await ethers.getContractFactory("AgentRegistry")).deploy();
    perms = await (await ethers.getContractFactory("PermissionManager")).deploy(await registry.getAddress());
    audit = await (await ethers.getContractFactory("AuditRegistry")).deploy(backend.address);
  });

  async function future(sec = 86400) { return (await time.latest()) + sec; }

  describe("AgentRegistry", () => {
    it("registers an agent and returns details", async () => {
      await expect(registry.registerAgent(agentId, "did:trustmesh:agent:1", id("doc")))
        .to.emit(registry, "AgentRegistered");
      const d = await registry.getAgentDetails(agentId);
      expect(d.owner).to.equal(owner.address);
      expect(d.did).to.equal("did:trustmesh:agent:1");
      expect(d.active).to.equal(true);
    });
    it("rejects duplicate registration", async () => {
      await registry.registerAgent(agentId, "did:x", id("doc"));
      await expect(registry.registerAgent(agentId, "did:x", id("doc"))).to.be.revertedWithCustomError(registry, "AgentAlreadyExists");
    });
    it("rejects invalid input", async () => {
      await expect(registry.registerAgent(ethers.ZeroHash, "did:x", id("d"))).to.be.revertedWithCustomError(registry, "InvalidInput");
      await expect(registry.registerAgent(agentId, "", id("d"))).to.be.revertedWithCustomError(registry, "InvalidInput");
      await expect(registry.registerAgent(agentId, "did:x", ethers.ZeroHash)).to.be.revertedWithCustomError(registry, "InvalidInput");
    });
    it("only the owner can update or deactivate", async () => {
      await registry.registerAgent(agentId, "did:x", id("doc"));
      await expect(registry.connect(other).updateAgentIdentity(agentId, "did:y", id("d2"))).to.be.revertedWithCustomError(registry, "NotAgentOwner");
      await expect(registry.connect(other).deactivateAgent(agentId)).to.be.revertedWithCustomError(registry, "NotAgentOwner");
      await registry.updateAgentIdentity(agentId, "did:y", id("d2"));
      expect((await registry.getAgentDetails(agentId)).did).to.equal("did:y");
      await registry.deactivateAgent(agentId);
      expect(await registry.isActive(agentId)).to.equal(false);
      await expect(registry.deactivateAgent(agentId)).to.be.revertedWithCustomError(registry, "AgentInactive");
    });
    it("reverts for unknown agent", async () => {
      await expect(registry.getAgentDetails(id("nope"))).to.be.revertedWithCustomError(registry, "AgentNotFound");
    });
  });

  describe("PermissionManager", () => {
    beforeEach(async () => { await registry.registerAgent(agentId, "did:x", id("doc")); });

    it("grants and checks a permission within limits", async () => {
      await expect(perms.grantPermission(permId, agentId, SEARCH | COMPARE | BOOK, 5000, await future(), true, id("hotel booking")))
        .to.emit(perms, "PermissionGranted");
      const [ok, reason] = await perms.checkPermission(permId, BOOK, 4500);
      expect(ok).to.equal(true); expect(reason).to.equal("OK");
    });
    it("rejects spend above the limit (budget violation)", async () => {
      await perms.grantPermission(permId, agentId, BOOK, 5000, await future(), true, id("p"));
      const [ok, reason] = await perms.checkPermission(permId, BOOK, 7000);
      expect(ok).to.equal(false); expect(reason).to.equal("SPEND_LIMIT_EXCEEDED");
    });
    it("rejects actions not granted", async () => {
      await perms.grantPermission(permId, agentId, SEARCH, 5000, await future(), true, id("p"));
      const [ok, reason] = await perms.checkPermission(permId, PAY, 10);
      expect(ok).to.equal(false); expect(reason).to.equal("ACTION_NOT_ALLOWED");
    });
    it("rejects multi-bit / zero action", async () => {
      await perms.grantPermission(permId, agentId, SEARCH | BOOK, 5000, await future(), true, id("p"));
      expect((await perms.checkPermission(permId, SEARCH | BOOK, 0))[1]).to.equal("INVALID_ACTION");
      expect((await perms.checkPermission(permId, 0, 0))[1]).to.equal("INVALID_ACTION");
    });
    it("expires after expiresAt", async () => {
      await perms.grantPermission(permId, agentId, BOOK, 5000, await future(3600), true, id("p"));
      await time.increase(3601);
      const [ok, reason] = await perms.checkPermission(permId, BOOK, 100);
      expect(ok).to.equal(false); expect(reason).to.equal("EXPIRED");
    });
    it("revocation blocks immediately; double revoke reverts", async () => {
      await perms.grantPermission(permId, agentId, BOOK, 5000, await future(), true, id("p"));
      await expect(perms.revokePermission(permId)).to.emit(perms, "PermissionRevoked");
      const [ok, reason] = await perms.checkPermission(permId, BOOK, 100);
      expect(ok).to.equal(false); expect(reason).to.equal("REVOKED");
      await expect(perms.revokePermission(permId)).to.be.revertedWithCustomError(perms, "AlreadyRevoked");
    });
    it("UNAUTHORIZED: non-owner cannot grant, update or revoke", async () => {
      await expect(perms.connect(other).grantPermission(permId, agentId, BOOK, 5000, await future(), true, id("p")))
        .to.be.revertedWithCustomError(perms, "NotAgentOwner");
      await perms.grantPermission(permId, agentId, BOOK, 5000, await future(), true, id("p"));
      await expect(perms.connect(other).updatePermission(permId, BOOK, 999999, await future(), false))
        .to.be.revertedWithCustomError(perms, "NotPermissionOwner");
      await expect(perms.connect(other).revokePermission(permId)).to.be.revertedWithCustomError(perms, "NotPermissionOwner");
    });
    it("owner can update limits; cannot update after revoke", async () => {
      await perms.grantPermission(permId, agentId, BOOK, 5000, await future(), true, id("p"));
      await expect(perms.updatePermission(permId, BOOK | SEARCH, 3000, await future(), true)).to.emit(perms, "PermissionUpdated");
      expect((await perms.checkPermission(permId, BOOK, 4000))[1]).to.equal("SPEND_LIMIT_EXCEEDED");
      await perms.revokePermission(permId);
      await expect(perms.updatePermission(permId, BOOK, 3000, await future(), true)).to.be.revertedWithCustomError(perms, "AlreadyRevoked");
    });
    it("blocks permission when agent is deactivated", async () => {
      await perms.grantPermission(permId, agentId, BOOK, 5000, await future(), true, id("p"));
      await registry.deactivateAgent(agentId);
      expect((await perms.checkPermission(permId, BOOK, 1))[1]).to.equal("AGENT_INACTIVE");
      await expect(perms.grantPermission(id("perm:2"), agentId, BOOK, 5000, await future(), true, id("p")))
        .to.be.revertedWithCustomError(perms, "AgentNotActive");
    });
    it("validates grant input", async () => {
      await expect(perms.grantPermission(permId, agentId, 0, 5000, await future(), true, id("p"))).to.be.revertedWithCustomError(perms, "InvalidInput");
      await expect(perms.grantPermission(permId, agentId, 1 << 7, 5000, await future(), true, id("p"))).to.be.revertedWithCustomError(perms, "InvalidInput");
      await expect(perms.grantPermission(permId, agentId, BOOK, 5000, (await time.latest()) - 1, true, id("p"))).to.be.revertedWithCustomError(perms, "InvalidInput");
      await perms.grantPermission(permId, agentId, BOOK, 5000, await future(), true, id("p"));
      await expect(perms.grantPermission(permId, agentId, BOOK, 5000, await future(), true, id("p"))).to.be.revertedWithCustomError(perms, "PermissionAlreadyExists");
    });
    it("unknown permission", async () => {
      expect((await perms.checkPermission(id("none"), BOOK, 1))[1]).to.equal("PERMISSION_NOT_FOUND");
      await expect(perms.getPermissionDetails(id("none"))).to.be.revertedWithCustomError(perms, "PermissionNotFound");
    });
  });

  describe("AuditRegistry", () => {
    it("only RECORDER_ROLE can record", async () => {
      await expect(audit.connect(other).recordEvent(id("e1"), agentId, "PERMISSION_GRANTED"))
        .to.be.revertedWithCustomError(audit, "AccessControlUnauthorizedAccount");
    });
    it("records and verifies an event hash; rejects duplicates", async () => {
      await expect(audit.connect(backend).recordEvent(id("e1"), agentId, "PERMISSION_GRANTED")).to.emit(audit, "AuditEventRecorded");
      const r = await audit.verifyEventHash(id("e1"));
      expect(r.exists).to.equal(true);
      expect(r.recorder).to.equal(backend.address);
      expect(r.eventType).to.equal("PERMISSION_GRANTED");
      expect((await audit.verifyEventHash(id("unknown"))).exists).to.equal(false);
      expect(await audit.totalRecords()).to.equal(1n);
      await expect(audit.connect(backend).recordEvent(id("e1"), agentId, "X")).to.be.revertedWithCustomError(audit, "HashAlreadyRecorded");
    });
    it("validates input", async () => {
      await expect(audit.connect(backend).recordEvent(ethers.ZeroHash, agentId, "X")).to.be.revertedWithCustomError(audit, "InvalidInput");
      await expect(audit.connect(backend).recordEvent(id("e2"), agentId, "")).to.be.revertedWithCustomError(audit, "InvalidInput");
    });
    it("admin can grant recorder role to another account", async () => {
      const role = await audit.RECORDER_ROLE();
      await audit.connect(backend).grantRole(role, other.address);
      await audit.connect(other).recordEvent(id("e3"), agentId, "OK");
      expect((await audit.verifyEventHash(id("e3"))).exists).to.equal(true);
    });
  });
});
