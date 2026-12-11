// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

/// @title TrustMesh AuditRegistry
/// @notice Append-only registry of hashes of off-chain audit records. Only
///         addresses with RECORDER_ROLE (the TrustMesh backend) may record.
///         No personal data is stored: only a hash, an event type label and a subject id.
contract AuditRegistry is AccessControl {
    bytes32 public constant RECORDER_ROLE = keccak256("RECORDER_ROLE");

    struct Record {
        address recorder;
        uint64 timestamp;
        uint64 blockNumber;
        bytes32 subjectId;
        string eventType;
    }

    mapping(bytes32 => Record) private _records;
    uint256 public totalRecords;

    event AuditEventRecorded(bytes32 indexed eventHash, bytes32 indexed subjectId, string eventType, address indexed recorder);

    error HashAlreadyRecorded(bytes32 eventHash);
    error InvalidInput(string reason);

    constructor(address admin) {
        if (admin == address(0)) revert InvalidInput("admin is zero");
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(RECORDER_ROLE, admin);
    }

    function recordEvent(bytes32 eventHash, bytes32 subjectId, string calldata eventType)
        external
        onlyRole(RECORDER_ROLE)
    {
        if (eventHash == bytes32(0)) revert InvalidInput("eventHash is zero");
        uint256 len = bytes(eventType).length;
        if (len == 0 || len > 64) revert InvalidInput("eventType length");
        if (_records[eventHash].recorder != address(0)) revert HashAlreadyRecorded(eventHash);

        _records[eventHash] = Record({
            recorder: msg.sender,
            timestamp: uint64(block.timestamp),
            blockNumber: uint64(block.number),
            subjectId: subjectId,
            eventType: eventType
        });
        totalRecords += 1;
        emit AuditEventRecorded(eventHash, subjectId, eventType, msg.sender);
    }

    function verifyEventHash(bytes32 eventHash)
        external
        view
        returns (bool exists, address recorder, uint64 timestamp, uint64 blockNumber, bytes32 subjectId, string memory eventType)
    {
        Record storage r = _records[eventHash];
        if (r.recorder == address(0)) return (false, address(0), 0, 0, bytes32(0), "");
        return (true, r.recorder, r.timestamp, r.blockNumber, r.subjectId, r.eventType);
    }
}
