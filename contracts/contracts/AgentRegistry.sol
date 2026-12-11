// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title TrustMesh AgentRegistry
/// @notice On-chain registry of AI agent identity references. Stores only
///         identifiers and hashes — never private data or full credentials.
contract AgentRegistry {
    struct Agent {
        address owner;
        string did;            // DID-inspired identifier, e.g. did:trustmesh:agent:<id>
        bytes32 identityHash;  // hash of the off-chain identity document / public key reference
        uint64 registeredAt;
        uint64 updatedAt;
        bool active;
    }

    mapping(bytes32 => Agent) private _agents;

    event AgentRegistered(bytes32 indexed agentId, address indexed owner, string did, bytes32 identityHash);
    event AgentIdentityUpdated(bytes32 indexed agentId, address indexed owner, string did, bytes32 identityHash);
    event AgentDeactivated(bytes32 indexed agentId, address indexed owner);

    error AgentAlreadyExists(bytes32 agentId);
    error AgentNotFound(bytes32 agentId);
    error NotAgentOwner(bytes32 agentId, address caller);
    error InvalidInput(string reason);
    error AgentInactive(bytes32 agentId);

    modifier onlyAgentOwner(bytes32 agentId) {
        Agent storage a = _agents[agentId];
        if (a.owner == address(0)) revert AgentNotFound(agentId);
        if (a.owner != msg.sender) revert NotAgentOwner(agentId, msg.sender);
        _;
    }

    function registerAgent(bytes32 agentId, string calldata did, bytes32 identityHash) external {
        if (agentId == bytes32(0)) revert InvalidInput("agentId is zero");
        if (bytes(did).length == 0 || bytes(did).length > 256) revert InvalidInput("did length");
        if (identityHash == bytes32(0)) revert InvalidInput("identityHash is zero");
        if (_agents[agentId].owner != address(0)) revert AgentAlreadyExists(agentId);

        _agents[agentId] = Agent({
            owner: msg.sender,
            did: did,
            identityHash: identityHash,
            registeredAt: uint64(block.timestamp),
            updatedAt: uint64(block.timestamp),
            active: true
        });
        emit AgentRegistered(agentId, msg.sender, did, identityHash);
    }

    function updateAgentIdentity(bytes32 agentId, string calldata did, bytes32 identityHash)
        external
        onlyAgentOwner(agentId)
    {
        Agent storage a = _agents[agentId];
        if (!a.active) revert AgentInactive(agentId);
        if (bytes(did).length == 0 || bytes(did).length > 256) revert InvalidInput("did length");
        if (identityHash == bytes32(0)) revert InvalidInput("identityHash is zero");
        a.did = did;
        a.identityHash = identityHash;
        a.updatedAt = uint64(block.timestamp);
        emit AgentIdentityUpdated(agentId, msg.sender, did, identityHash);
    }

    function deactivateAgent(bytes32 agentId) external onlyAgentOwner(agentId) {
        Agent storage a = _agents[agentId];
        if (!a.active) revert AgentInactive(agentId);
        a.active = false;
        a.updatedAt = uint64(block.timestamp);
        emit AgentDeactivated(agentId, msg.sender);
    }

    function getAgentDetails(bytes32 agentId)
        external
        view
        returns (address owner, string memory did, bytes32 identityHash, uint64 registeredAt, uint64 updatedAt, bool active)
    {
        Agent storage a = _agents[agentId];
        if (a.owner == address(0)) revert AgentNotFound(agentId);
        return (a.owner, a.did, a.identityHash, a.registeredAt, a.updatedAt, a.active);
    }

    function ownerOf(bytes32 agentId) external view returns (address) {
        return _agents[agentId].owner;
    }

    function isActive(bytes32 agentId) external view returns (bool) {
        return _agents[agentId].active;
    }
}
