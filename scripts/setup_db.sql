CREATE DATABASE IF NOT EXISTS it_compliance
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE it_compliance;

-- NOTE: MySQL rejects literal defaults on JSON columns (error 1101).
-- Expression defaults like DEFAULT ('{}') require MySQL 8.0.13+.

-- Roles table
CREATE TABLE roles (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(50) NOT NULL UNIQUE,
    description VARCHAR(255),
    permissions JSON NOT NULL DEFAULT ('{}'),
    is_system_role BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Users table
CREATE TABLE users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(100) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(200) NOT NULL,
    role_id INT NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    mfa_enabled BOOLEAN DEFAULT FALSE,
    mfa_secret VARCHAR(255),
    last_login TIMESTAMP NULL,
    failed_login_attempts INT DEFAULT 0,
    locked_until TIMESTAMP NULL,
    password_changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (role_id) REFERENCES roles(id)
) ENGINE=InnoDB;

-- Departments table
CREATE TABLE departments (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    description VARCHAR(255),
    manager_name VARCHAR(200),
    manager_email VARCHAR(255),
    parent_id INT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (parent_id) REFERENCES departments(id)
) ENGINE=InnoDB;

-- Endpoints table
CREATE TABLE endpoints (
    id INT AUTO_INCREMENT PRIMARY KEY,
    computer_name VARCHAR(100) NOT NULL,
    asset_tag VARCHAR(50) UNIQUE,
    serial_number VARCHAR(100),
    manufacturer VARCHAR(100),
    model VARCHAR(100),
    operating_system VARCHAR(100),
    windows_edition VARCHAR(50),
    windows_build VARCHAR(50),
    ip_address VARCHAR(45),
    mac_address VARCHAR(17),
    domain_name VARCHAR(100),
    logged_in_user VARCHAR(100),
    department_id INT,
    location VARCHAR(200),
    last_checkin TIMESTAMP NULL,
    agent_version VARCHAR(20),
    agent_id VARCHAR(100) UNIQUE,
    status ENUM('online', 'offline', 'maintenance', 'decommissioned') DEFAULT 'offline',
    compliance_score DECIMAL(5,2) DEFAULT 0,
    is_registered BOOLEAN DEFAULT TRUE,
    registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (department_id) REFERENCES departments(id),
    INDEX idx_status (status),
    INDEX idx_compliance (compliance_score),
    INDEX idx_last_checkin (last_checkin),
    INDEX idx_department (department_id)
) ENGINE=InnoDB;

-- Endpoint groups
CREATE TABLE endpoint_groups (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    description VARCHAR(255),
    group_type ENUM('department', 'pilot', 'production', 'custom') DEFAULT 'custom',
    is_active BOOLEAN DEFAULT TRUE,
    created_by INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(id)
) ENGINE=InnoDB;

-- Endpoint group members
CREATE TABLE endpoint_group_members (
    id INT AUTO_INCREMENT PRIMARY KEY,
    group_id INT NOT NULL,
    endpoint_id INT NOT NULL,
    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    added_by INT,
    FOREIGN KEY (group_id) REFERENCES endpoint_groups(id) ON DELETE CASCADE,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE CASCADE,
    FOREIGN KEY (added_by) REFERENCES users(id),
    UNIQUE KEY uk_group_endpoint (group_id, endpoint_id)
) ENGINE=InnoDB;

-- Policies table
CREATE TABLE policies (
    id INT AUTO_INCREMENT PRIMARY KEY,
    policy_id VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    category ENUM('usb', 'windows_update', 'security_patch', 'antivirus', 'firewall', 'bitlocker', 'software', 'account_security', 'screen_lock', 'custom') NOT NULL,
    description TEXT,
    settings JSON NOT NULL DEFAULT ('{}'),
    compliance_rules JSON NOT NULL DEFAULT ('{}'),
    priority INT DEFAULT 100,
    enforcement_mode ENUM('monitor', 'enforce', 'audit') DEFAULT 'monitor',
    version INT DEFAULT 1,
    is_enabled BOOLEAN DEFAULT TRUE,
    created_by INT,
    deployment_status ENUM('draft', 'testing', 'pilot', 'deployed', 'retired') DEFAULT 'draft',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(id),
    INDEX idx_category (category),
    INDEX idx_status (deployment_status)
) ENGINE=InnoDB;

-- Policy assignments
CREATE TABLE policy_assignments (
    id INT AUTO_INCREMENT PRIMARY KEY,
    policy_id INT NOT NULL,
    target_type ENUM('endpoint', 'group', 'department', 'all') NOT NULL,
    target_id INT,
    is_exclusion BOOLEAN DEFAULT FALSE,
    assigned_by INT,
    assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (policy_id) REFERENCES policies(id) ON DELETE CASCADE,
    FOREIGN KEY (assigned_by) REFERENCES users(id),
    INDEX idx_policy (policy_id),
    INDEX idx_target (target_type, target_id)
) ENGINE=InnoDB;

-- Policy results
CREATE TABLE policy_results (
    id INT AUTO_INCREMENT PRIMARY KEY,
    policy_id INT NOT NULL,
    endpoint_id INT NOT NULL,
    is_compliant BOOLEAN DEFAULT FALSE,
    compliance_details JSON DEFAULT ('{}'),
    checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    enforcement_status ENUM('pending', 'applied', 'failed', 'not_applicable', 'verified') DEFAULT 'pending',
    enforcement_message TEXT,
    previous_value TEXT,
    current_value TEXT,
    FOREIGN KEY (policy_id) REFERENCES policies(id) ON DELETE CASCADE,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE CASCADE,
    INDEX idx_policy_endpoint (policy_id, endpoint_id),
    INDEX idx_compliant (is_compliant),
    INDEX idx_checked (checked_at)
) ENGINE=InnoDB;

-- Policy exceptions
CREATE TABLE policy_exceptions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    policy_id INT NOT NULL,
    endpoint_id INT NOT NULL,
    reason TEXT NOT NULL,
    approved_by INT,
    status ENUM('pending', 'approved', 'rejected', 'expired') DEFAULT 'pending',
    expires_at TIMESTAMP NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (policy_id) REFERENCES policies(id),
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id),
    FOREIGN KEY (approved_by) REFERENCES users(id)
) ENGINE=InnoDB;

-- Update inventory
CREATE TABLE update_inventory (
    id INT AUTO_INCREMENT PRIMARY KEY,
    endpoint_id INT NOT NULL,
    update_id VARCHAR(100) NOT NULL,
    title VARCHAR(500),
    description TEXT,
    kb_article VARCHAR(20),
    classification ENUM('security', 'critical', 'feature', 'driver', 'definition', 'other') DEFAULT 'other',
    severity ENUM('critical', 'important', 'moderate', 'low', 'unspecified') DEFAULT 'unspecified',
    status ENUM('installed', 'pending', 'failed', 'not_applicable', 'awaiting_reboot', 'downloading') DEFAULT 'pending',
    install_date TIMESTAMP NULL,
    failure_reason TEXT,
    detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE CASCADE,
    INDEX idx_endpoint (endpoint_id),
    INDEX idx_status (status),
    INDEX idx_classification (classification)
) ENGINE=InnoDB;

-- Patch inventory
CREATE TABLE patch_inventory (
    id INT AUTO_INCREMENT PRIMARY KEY,
    patch_id VARCHAR(50) NOT NULL UNIQUE,
    title VARCHAR(500) NOT NULL,
    description TEXT,
    kb_article VARCHAR(20),
    severity ENUM('critical', 'high', 'medium', 'low') DEFAULT 'medium',
    release_date DATE,
    affected_products TEXT,
    cve_ids JSON DEFAULT ('[]'),
    is_superseded BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Patch status per endpoint
CREATE TABLE endpoint_patches (
    id INT AUTO_INCREMENT PRIMARY KEY,
    endpoint_id INT NOT NULL,
    patch_id INT NOT NULL,
    status ENUM('missing', 'installed', 'failed', 'not_applicable', 'pending') DEFAULT 'missing',
    installed_date TIMESTAMP NULL,
    failure_reason TEXT,
    detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE CASCADE,
    FOREIGN KEY (patch_id) REFERENCES patch_inventory(id) ON DELETE CASCADE,
    UNIQUE KEY uk_endpoint_patch (endpoint_id, patch_id)
) ENGINE=InnoDB;

-- Antivirus status
CREATE TABLE antivirus_status (
    id INT AUTO_INCREMENT PRIMARY KEY,
    endpoint_id INT NOT NULL UNIQUE,
    product_name VARCHAR(200),
    product_version VARCHAR(50),
    is_installed BOOLEAN DEFAULT FALSE,
    real_time_protection BOOLEAN DEFAULT FALSE,
    definition_version VARCHAR(100),
    definition_date TIMESTAMP NULL,
    last_scan_date TIMESTAMP NULL,
    last_scan_type ENUM('quick', 'full', 'custom', 'none') DEFAULT 'none',
    threats_detected INT DEFAULT 0,
    service_status ENUM('running', 'stopped', 'disabled', 'unknown') DEFAULT 'unknown',
    engine_version VARCHAR(50),
    is_compliant BOOLEAN DEFAULT FALSE,
    checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Firewall status
CREATE TABLE firewall_status (
    id INT AUTO_INCREMENT PRIMARY KEY,
    endpoint_id INT NOT NULL UNIQUE,
    domain_profile_enabled BOOLEAN DEFAULT FALSE,
    private_profile_enabled BOOLEAN DEFAULT FALSE,
    public_profile_enabled BOOLEAN DEFAULT FALSE,
    domain_inbound_action VARCHAR(20),
    private_inbound_action VARCHAR(20),
    public_inbound_action VARCHAR(20),
    is_compliant BOOLEAN DEFAULT FALSE,
    checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- USB events
CREATE TABLE usb_events (
    id INT AUTO_INCREMENT PRIMARY KEY,
    endpoint_id INT NOT NULL,
    device_id VARCHAR(255),
    device_name VARCHAR(255),
    device_type ENUM('storage', 'hid', 'printer', 'network', 'other') DEFAULT 'storage',
    manufacturer VARCHAR(200),
    serial_number VARCHAR(200),
    vendor_id VARCHAR(10),
    product_id VARCHAR(10),
    action ENUM('connected', 'disconnected', 'blocked', 'allowed') DEFAULT 'connected',
    is_authorized BOOLEAN DEFAULT FALSE,
    user_name VARCHAR(100),
    event_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE CASCADE,
    INDEX idx_endpoint (endpoint_id),
    INDEX idx_event_time (event_time),
    INDEX idx_authorized (is_authorized)
) ENGINE=InnoDB;

-- USB allowlist
CREATE TABLE usb_allowlist (
    id INT AUTO_INCREMENT PRIMARY KEY,
    device_id VARCHAR(255),
    vendor_id VARCHAR(10),
    product_id VARCHAR(10),
    serial_number VARCHAR(200),
    description VARCHAR(255),
    allowed_departments JSON DEFAULT ('[]'),
    access_level ENUM('full', 'read_only', 'blocked') DEFAULT 'full',
    approved_by INT,
    expires_at TIMESTAMP NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (approved_by) REFERENCES users(id)
) ENGINE=InnoDB;

-- Software inventory
CREATE TABLE software_inventory (
    id INT AUTO_INCREMENT PRIMARY KEY,
    endpoint_id INT NOT NULL,
    name VARCHAR(300) NOT NULL,
    version VARCHAR(100),
    publisher VARCHAR(200),
    install_date DATE,
    install_location VARCHAR(500),
    size_bytes BIGINT,
    is_system_component BOOLEAN DEFAULT FALSE,
    uninstall_string VARCHAR(500),
    detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE CASCADE,
    INDEX idx_endpoint (endpoint_id),
    INDEX idx_name (name)
) ENGINE=InnoDB;

-- Software lists (allow/block)
CREATE TABLE software_lists (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(300) NOT NULL,
    publisher VARCHAR(200),
    list_type ENUM('allow', 'block') NOT NULL,
    reason VARCHAR(500),
    added_by INT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (added_by) REFERENCES users(id)
) ENGINE=InnoDB;

-- Device security status
CREATE TABLE device_security (
    id INT AUTO_INCREMENT PRIMARY KEY,
    endpoint_id INT NOT NULL UNIQUE,
    bitlocker_status ENUM('encrypted', 'encrypting', 'decrypted', 'suspended', 'unknown') DEFAULT 'unknown',
    bitlocker_percentage INT DEFAULT 0,
    encryption_method VARCHAR(50),
    tpm_present BOOLEAN DEFAULT FALSE,
    tpm_version VARCHAR(20),
    tpm_enabled BOOLEAN DEFAULT FALSE,
    secure_boot_enabled BOOLEAN DEFAULT FALSE,
    uefi_enabled BOOLEAN DEFAULT FALSE,
    local_admin_accounts JSON DEFAULT ('[]'),
    laps_configured BOOLEAN DEFAULT FALSE,
    laps_password_expiry TIMESTAMP NULL,
    screen_lock_timeout INT DEFAULT 0,
    is_compliant BOOLEAN DEFAULT FALSE,
    checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Alerts
CREATE TABLE alerts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    alert_type VARCHAR(100) NOT NULL,
    severity ENUM('critical', 'high', 'medium', 'low') DEFAULT 'medium',
    title VARCHAR(300) NOT NULL,
    description TEXT,
    endpoint_id INT,
    policy_id INT,
    status ENUM('open', 'acknowledged', 'investigating', 'resolved', 'closed') DEFAULT 'open',
    assigned_to INT,
    acknowledged_by INT,
    acknowledged_at TIMESTAMP NULL,
    resolved_at TIMESTAMP NULL,
    resolution_notes TEXT,
    is_muted BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id),
    FOREIGN KEY (policy_id) REFERENCES policies(id),
    FOREIGN KEY (assigned_to) REFERENCES users(id),
    FOREIGN KEY (acknowledged_by) REFERENCES users(id),
    INDEX idx_severity (severity),
    INDEX idx_status (status),
    INDEX idx_created (created_at)
) ENGINE=InnoDB;

-- Alert notes
CREATE TABLE alert_notes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    alert_id INT NOT NULL,
    user_id INT NOT NULL,
    note TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (alert_id) REFERENCES alerts(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

-- Audit logs
CREATE TABLE audit_logs (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    user_id INT,
    username VARCHAR(100),
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(100),
    resource_id VARCHAR(100),
    previous_value JSON,
    new_value JSON,
    result ENUM('success', 'failure', 'error') DEFAULT 'success',
    source_ip VARCHAR(45),
    user_agent VARCHAR(500),
    details TEXT,
    INDEX idx_timestamp (timestamp),
    INDEX idx_user (user_id),
    INDEX idx_action (action),
    INDEX idx_resource (resource_type, resource_id)
) ENGINE=InnoDB;

-- Integrations
CREATE TABLE integrations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    integration_type ENUM('active_directory', 'wsus', 'defender', 'intune', 'email', 'syslog', 'custom') NOT NULL,
    config JSON NOT NULL DEFAULT ('{}'),
    is_enabled BOOLEAN DEFAULT FALSE,
    status ENUM('connected', 'disconnected', 'error', 'not_configured') DEFAULT 'not_configured',
    last_sync TIMESTAMP NULL,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Computer accounts mirrored from Active Directory (filled by the integration's sync)
CREATE TABLE directory_computers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    integration_id INT NOT NULL,
    object_guid VARCHAR(36) NOT NULL,
    name VARCHAR(100) NOT NULL,
    dns_hostname VARCHAR(255),
    distinguished_name VARCHAR(500),
    ou VARCHAR(500),
    operating_system VARCHAR(100),
    os_version VARCHAR(50),
    enabled BOOLEAN DEFAULT TRUE,
    last_logon DATETIME NULL,
    when_created DATETIME NULL,
    description VARCHAR(255),
    endpoint_id INT NULL,
    first_seen DATETIME NULL,
    last_seen DATETIME NULL,
    UNIQUE KEY uq_directory_computer_guid (integration_id, object_guid),
    INDEX ix_directory_computers_name (name),
    INDEX ix_directory_computers_endpoint_id (endpoint_id),
    FOREIGN KEY (integration_id) REFERENCES integrations(id) ON DELETE CASCADE,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- System settings
CREATE TABLE system_settings (
    id INT AUTO_INCREMENT PRIMARY KEY,
    setting_key VARCHAR(100) NOT NULL UNIQUE,
    setting_value JSON NOT NULL,
    category VARCHAR(50),
    description VARCHAR(255),
    updated_by INT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (updated_by) REFERENCES users(id)
) ENGINE=InnoDB;

-- Compliance weights
CREATE TABLE compliance_weights (
    id INT AUTO_INCREMENT PRIMARY KEY,
    category VARCHAR(50) NOT NULL UNIQUE,
    weight DECIMAL(5,2) NOT NULL DEFAULT 0,
    threshold DECIMAL(5,2) NOT NULL DEFAULT 80,
    is_enabled BOOLEAN DEFAULT TRUE,
    updated_by INT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (updated_by) REFERENCES users(id)
) ENGINE=InnoDB;

-- Compliance history
CREATE TABLE compliance_history (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    endpoint_id INT NOT NULL,
    overall_score DECIMAL(5,2),
    category_scores JSON DEFAULT ('{}'),
    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE CASCADE,
    INDEX idx_endpoint_time (endpoint_id, recorded_at)
) ENGINE=InnoDB;

-- Agent versions
CREATE TABLE agent_versions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    version VARCHAR(20) NOT NULL UNIQUE,
    download_url VARCHAR(500),
    release_notes TEXT,
    is_current BOOLEAN DEFAULT FALSE,
    is_mandatory BOOLEAN DEFAULT FALSE,
    released_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Scheduled reports
CREATE TABLE scheduled_reports (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    report_type VARCHAR(50) NOT NULL,
    parameters JSON DEFAULT ('{}'),
    schedule_cron VARCHAR(100) NOT NULL,
    output_format ENUM('pdf', 'excel', 'csv') DEFAULT 'pdf',
    recipients JSON DEFAULT ('[]'),
    is_enabled BOOLEAN DEFAULT TRUE,
    last_run TIMESTAMP NULL,
    next_run TIMESTAMP NULL,
    created_by INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(id)
) ENGINE=InnoDB;

-- Maintenance windows
CREATE TABLE maintenance_windows (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    description VARCHAR(500),
    target_group_id INT,
    day_of_week TINYINT,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    allow_reboot BOOLEAN DEFAULT FALSE,
    is_enabled BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (target_group_id) REFERENCES endpoint_groups(id)
) ENGINE=InnoDB;

-- Agent command queue (server -> endpoint actions picked up on next check-in)
CREATE TABLE agent_commands (
    id INT AUTO_INCREMENT PRIMARY KEY,
    endpoint_id INT NOT NULL,
    command_type VARCHAR(50) NOT NULL,
    parameters JSON DEFAULT ('{}'),
    status ENUM('pending', 'delivered', 'completed', 'failed', 'cancelled', 'expired') DEFAULT 'pending',
    result_message TEXT,
    created_by INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    delivered_at TIMESTAMP NULL,
    completed_at TIMESTAMP NULL,
    expires_at TIMESTAMP NULL,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE CASCADE,
    FOREIGN KEY (created_by) REFERENCES users(id),
    INDEX idx_endpoint_status (endpoint_id, status)
) ENGINE=InnoDB;

-- Insert default roles
INSERT INTO roles (name, description, permissions, is_system_role) VALUES
('super_admin', 'Super Administrator', '{"all": true}', TRUE),
('it_admin', 'IT Administrator', '{"endpoints": true, "policies": true, "compliance": true, "updates": true, "patches": true, "antivirus": true, "firewall": true, "usb": true, "software": true, "security": true, "groups": true, "alerts": true, "reports": true, "integrations": true}', TRUE),
('security_admin', 'Security Administrator', '{"endpoints": {"read": true}, "policies": true, "compliance": true, "antivirus": true, "firewall": true, "usb": true, "alerts": true, "reports": true, "audit": true, "security": true}', TRUE),
('auditor', 'Auditor', '{"endpoints": {"read": true}, "policies": {"read": true}, "compliance": {"read": true}, "reports": true, "audit": {"read": true}}', TRUE),
('readonly', 'Read-only User', '{"endpoints": {"read": true}, "policies": {"read": true}, "compliance": {"read": true}}', TRUE);

-- Insert default compliance weights
INSERT INTO compliance_weights (category, weight, threshold) VALUES
('usb', 15.00, 80.00),
('windows_update', 20.00, 80.00),
('security_patch', 20.00, 80.00),
('antivirus', 20.00, 90.00),
('firewall', 10.00, 90.00),
('bitlocker', 10.00, 90.00),
('account_security', 5.00, 80.00);

-- Insert default system settings
INSERT INTO system_settings (setting_key, setting_value, category, description) VALUES
('agent_checkin_interval', '300', 'agent', 'Agent check-in interval in seconds'),
('offline_threshold_minutes', '30', 'agent', 'Minutes after which endpoint is marked offline'),
('compliance_threshold', '80', 'compliance', 'Minimum compliance score threshold'),
('alert_email_enabled', 'false', 'notifications', 'Enable email alerts'),
('session_timeout_minutes', '30', 'security', 'Session timeout in minutes'),
('max_failed_logins', '5', 'security', 'Maximum failed login attempts'),
('lockout_duration_minutes', '30', 'security', 'Account lockout duration in minutes');
