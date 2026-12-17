using FengxiangMusic.Pc.Models;

namespace FengxiangMusic.Pc.Services;

public sealed class AuthService
{
    private readonly ApiClient _api;

    public AuthService(ApiClient api) => _api = api;
    public User? User { get; private set; }
    public bool IsLoggedIn => User is not null;
    public bool NeedsSetup { get; private set; }
    public bool InviteRequired { get; private set; }
    public event EventHandler? Changed;

    public async Task<bool> RestoreAsync(CancellationToken ct = default)
    {
        var status = await _api.GetAuthStatusAsync(ct).ConfigureAwait(false);
        NeedsSetup = status.NeedsSetup;
        InviteRequired = status.InviteRequired;
        User = status.User;
        Changed?.Invoke(this, EventArgs.Empty);
        return User is not null;
    }

    public async Task LoginAsync(string name, string password, CancellationToken ct = default)
    {
        try
        {
            User = await _api.LoginAsync(name, password, ct).ConfigureAwait(false);
        }
        catch (ApiUnauthorizedException)
        {
            // 登录接口的 401 表示账号或密码错误，而不是已有会话过期。
            throw new ApiException("账号或密码错误");
        }
        Changed?.Invoke(this, EventArgs.Empty);
    }

    public async Task RegisterAsync(string name, string password, string invite, CancellationToken ct = default)
    {
        User = await _api.RegisterAsync(name, password, invite, ct).ConfigureAwait(false);
        Changed?.Invoke(this, EventArgs.Empty);
    }

    public async Task LogoutAsync(CancellationToken ct = default)
    {
        User = null;
        Changed?.Invoke(this, EventArgs.Empty);
        await _api.LogoutAsync(ct).ConfigureAwait(false);
    }
}
