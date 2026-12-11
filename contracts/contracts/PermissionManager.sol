// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AgentRegistry} from "./AgentRegistry.sol";

/// @title TrustMesh PermissionManager
/// @notice Least-privilege delegated permissions for registered agents.
///         Only the agent's owner (per AgentRegistry) can grant, modify or revoke.
contract PermissionManager {
    // Action bitmask. A permission grants a subset of these.
    uint32 public constant ACTION_SEARCH  = 1 << 0;
    uint32 public constant ACTION_READ    = 1 << 1;
    uint32 public constant ACTION_COMPARE = 1 << 2;
    uint32 public constant ACTION_BOOK    = 1 << 3;
    uint32 public constant ACTION_PAY     = 1 << 4;
    uint32 public constant ACTION_DATA    = 1 << 5;
    uint32 public constant ALL_ACTIONS    = (1 << 6) - 1;

    struct Permission {
        bytes32 agentId;
        address owner;
        uint32 actionMask;
        uint256 maxSpend;        // in whole INR (rupees); 0 = no spending allowed
        uint64 expiresAt;
        uint64 grantedAt;
        bool requiresApproval;
        bool revoked;
        bytes32 purposeHash;     // hash of the off-chain purpose text
    }

    AgentRegistry public immutable registry;
    mapping(bytes32 => Permission) private _permissions;

    event PermissionGranted(bytes32 indexed permissionId, bytes32 indexed agentId, address indexed owner, uint32 actionMask, uint256 maxSpend, uint64 expiresAt, bool requiresApproval);
    event PermissionUpdated(bytes32 indexed permissionId, address indexed owner, uint32 actionMask, uint256 maxSpend, uint64 expiresAt, bool requiresApproval);
    event PermissionRevoked(bytes32 indexed permissionId, bytes32 indexed agentId, address indexed owner);

    error PermissionAlreadyExists(bytes32 permissionId);
    error PermissionNotFound(bytes32 permissionId);
    error NotAgentOwner(bytes32 agentId, address caller);
    error NotPermissionOwner(bytes32 permissionId, address caller);
    error AgentNotActive(bytes32 agentId);
    error AlreadyRevoked(bytes32 permissionId);
    error InvalidInput(string reason);

    constructor(AgentRegistry registry_) {
        require(address(registry_) != address(0), "registry is zero");
        registry = registry_;
    }

    function grantPermission(
        bytes32 permissionId,
        bytes32 agentId,
        uint32 actionMask,
        uint256 maxSpend,
        uint64 expiresAt,
        bool requiresApproval,
        bytes32 purposeHash
    ) external {
        if (permissionId == bytes32(0)) revert InvalidInput("permissionId is zero");
        if (_permissions[permissionId].owner != address(0)) revert PermissionAlreadyExists(permissionId);
        if (actionMask == 0 || actionMask & ~ALL_ACTIONS != 0) revert InvalidInput("actionMask");
        if (expiresAt <= block.timestamp) revert InvalidInput("expiresAt in the past");

        address agentOwner = registry.ownerOf(agentId);
        if (agentOwner != msg.sender) revert NotAgentOwner(agentId, msg.sender);
        if (!registry.isActive(agentId)) revert AgentNotActive(agentId);

        _permissions[permissionId] = Permission({
            agentId: agentId,
            owner: msg.sender,
            actionMask: actionMask,
            maxSpend: maxSpend,
            expiresAt: expiresAt,
            grantedAt: uint64(block.timestamp),
            requiresApproval: requiresApproval,
            revoked: false,
            purposeHash: purposeHash
        });
        emit PermissionGranted(permissionId, agentId, msg.sender, actionMask, maxSpend, expiresAt, requiresApproval);
    }

    function updatePermission(
        bytes32 permissionId,
        uint32 actionMask,
        uint256 maxSpend,
        uint64 expiresAt,
        bool requiresApproval
    ) external {
        Permission storage p = _permissions[permissionId];
        if (p.owner == address(0)) revert PermissionNotFound(permissionId);
        if (p.owner != msg.sender) revert NotPermissionOwner(permissionId, msg.sender);
        if (p.revoked) revert AlreadyRevoked(permissionId);
        if (actionMask == 0 || actionMask & ~ALL_ACTIONS != 0) revert InvalidInput("actionMask");
        if (expiresAt <= block.timestamp) revert InvalidInput("expiresAt in the past");

        p.actionMask = actionMask;
        p.maxSpend = maxSpend;
        p.expiresAt = expiresAt;
        p.requiresApproval = requiresApproval;
        emit PermissionUpdated(permissionId, msg.sender, actionMask, maxSpend, expiresAt, requiresApproval);
    }

    function revokePermission(bytes32 permissionId) external {
        Permission storage p = _permissions[permissionId];
        if (p.owner == address(0)) revert PermissionNotFound(permissionId);
        if (p.owner != msg.sender) revert NotPermissionOwner(permissionId, msg.sender);
        if (p.revoked) revert AlreadyRevoked(permissionId);
        p.revoked = true;
        emit PermissionRevoked(permissionId, p.agentId, msg.sender);
    }

    /// @notice Pure policy check. Does not mutate state.
    /// @param action a single ACTION_* bit
    /// @param amount spend in whole INR attached to this request (0 if none)
    function checkPermission(bytes32 permissionId, uint32 action, uint256 amount)
        external
        view
        returns (bool allowed, string memory reason)
    {
        Permission storage p = _permissions[permissionId];
        if (p.owner == address(0)) return (false, "PERMISSION_NOT_FOUND");
        if (p.revoked) return (false, "REVOKED");
        if (block.timestamp >= p.expiresAt) return (false, "EXPIRED");
        if (!registry.isActive(p.agentId)) return (false, "AGENT_INACTIVE");
        if (action == 0 || action & (action - 1) != 0) return (false, "INVALID_ACTION");
        if (p.actionMask & action == 0) return (false, "ACTION_NOT_ALLOWED");
        if (amount > p.maxSpend) return (false, "SPEND_LIMIT_EXCEEDED");
        return (true, "OK");
    }

    function getPermissionDetails(bytes32 permissionId)
        external
        view
        returns (
            bytes32 agentId, address owner, uint32 actionMask, uint256 maxSpend,
            uint64 expiresAt, uint64 grantedAt, bool requiresApproval, bool revoked, bytes32 purposeHash
        )
    {
        Permission storage p = _permissions[permissionId];
        if (p.owner == address(0)) revert PermissionNotFound(permissionId);
        return (p.agentId, p.owner, p.actionMask, p.maxSpend, p.expiresAt, p.grantedAt, p.requiresApproval, p.revoked, p.purposeHash);
    }
}
