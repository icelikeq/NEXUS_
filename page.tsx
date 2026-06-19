import { login, signup } from './actions'

export default async function LoginPage(props: {
    searchParams: Promise<{ error?: string }>
}) {
    const searchParams = await props.searchParams;
    const errorMessage = searchParams.error;

    return (
        <div className="flex flex-col gap-4 p-8">
            <form className="flex flex-col gap-2">
                {errorMessage && (
                    <div className="bg-red-100 border border-red-400 text-red-700 px-4 py-2 rounded relative mb-4">
                        {errorMessage}
                    </div>
                )}
                <label htmlFor="email">Email:</label>
                <input id="email" name="email" type="email" required className="border p-2" />
                <label htmlFor="password">Password:</label>
                <input id="password" name="password" type="password" required className="border p-2" />
                <button formAction={login} className="bg-blue-500 text-white p-2 rounded">Log in</button>
                <button formAction={signup} className="border p-2 rounded">Sign up</button>
            </form>
        </div>
    )
}