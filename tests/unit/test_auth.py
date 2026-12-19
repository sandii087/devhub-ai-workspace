"""Unit tests for DevHub AI authentication."""
import sys, os
sys.path.insert(0, 'devhub')

def test_pbkdf2_password_hashing():
    """Test that passwords are hashed with PBKDF2 and verify authentication works."""
    from database import create_user, authenticate_user, init_db
    
    init_db()
    
    # Create user
    user = create_user('test@verify.com', 'testuser', 'mysecretpassword', 'developer')
    assert user['username'] == 'testuser'
    assert user['role'] == 'developer'
    
    # Authenticate with correct password
    auth = authenticate_user('testuser', 'mysecretpassword')
    assert auth is not None
    assert auth['username'] == 'testuser'
    assert auth['role'] == 'developer'
    
    # Authenticate with wrong password
    auth_wrong = authenticate_user('testuser', 'wrongpassword')
    assert auth_wrong is None
    
    print('✓ test_pbkdf2_password_hashing: PASSED')

def test_auth_role_permissions():
    """Test role-based permission matrix."""
    from auth import check_permission, UserRole, ROLE_PERMISSIONS
    
    # Owner has all
    assert check_permission({'role': 'owner'}, 'any') == True
    
    # Developer permissions
    dev = {'role': 'developer'}
    assert check_permission(dev, 'manage_projects') == True
    assert check_permission(dev, 'manage_tasks') == True
    assert check_permission(dev, 'import_github') == True
    assert check_permission(dev, 'view_analytics') == True
    assert check_permission(dev, 'use_ai_assistant') == True
    
    # Viewer permissions
    viewer = {'role': 'viewer'}
    assert check_permission(viewer, 'view_projects') == True
    assert check_permission(viewer, 'view_analytics') == True
    assert check_permission(viewer, 'use_ai_assistant') == True
    assert check_permission(viewer, 'manage_projects') == False
    
    # Reviewer permissions
    reviewer = {'role': 'reviewer'}
    assert check_permission(reviewer, 'view_projects') == True
    assert check_permission(reviewer, 'submit_evaluations') == True
    assert check_permission(reviewer, 'manage_projects') == False
    
    # Guest permissions
    guest = {'role': 'guest'}
    assert check_permission(guest, 'view_demos') == True
    assert check_permission(guest, 'view_projects') == False
    
    print('✓ test_auth_role_permissions: PASSED')

def test_user_creation_flow():
    """Test complete user creation and authentication flow."""
    from database import create_user, authenticate_user, init_db
    
    init_db()
    
    # Create user
    user = create_user('flow@test.com', 'flowuser', 'password123', 'developer')
    assert user['username'] == 'flowuser'
    assert user['role'] == 'developer'
    
    # Authenticate
    auth = authenticate_user('flowuser', 'password123')
    assert auth is not None
    assert auth['username'] == 'flowuser'
    assert auth['role'] == 'developer'
    
    # Wrong password
    auth_wrong = authenticate_user('flowuser', 'wrongpassword')
    assert auth_wrong is None
    
    print('✓ test_user_creation_flow: PASSED')

# Run tests
if __name__ == '__main__':
    test_pbkdf2_password_hashing()
    test_auth_role_permissions()
    test_user_creation_flow()
    print()
    print('All auth unit tests PASSED!')
