do_tmux() {
	if [ $# -eq 2 ]; then
		case "$2" in
		pm|phys|physical)
			phys_tmux "$1"
			;;
		docker)
			docker_tmux "$1" true
			;;
		non_root_docker)
			docker_tmux "$1" false
			;;
		vm)
			vm_tmux "$1"
			;;
		*)
			usage
			;;
		esac
	elif [ $# -eq 1 ]; then
		docker_tmux "$1" true
	elif [ $# -eq 0 ]; then
		$ssh_cmd
	else
		usage
	fi
}

usage() {
	echo "用法: bash $0 <tmux-session-name> <pm/docker(默认docker)>"
}

docker_tmux() {
	local session_name=$1
	local is_root=$2

	local username=chenxiaosong
	if [ "$is_root" = "true" ]; then
		username=root
	fi

	# 退出tmux立刻回到原来的环境
	$ssh_cmd " \
	docker exec -it -u $username workspace-fedora bash -c ' \
	export LC_ALL=zh_CN.UTF-8; \
	if tmux has-session -t $session_name 2>/dev/null; then \
		tmux att -t $session_name; \
	else \
		tmux new -t $session_name; \
	fi \
	'"
	# 加上下面的，退出tmux不会立刻回到原来的环境
	# exec bash'; exec bash -l"
}

vm_tmux() {
	# 退出tmux立刻回到原来的环境
	$ssh_cmd " \
	. vm-ssh.sh ' \
	export LC_ALL=zh_CN.UTF-8; \
	if tmux has-session -t $1 2>/dev/null; then \
		tmux att -t $1; \
	else \
		tmux new -t $1; \
	fi \
	'"
	# 加上下面的，退出tmux不会立刻回到原来的环境
	# exec bash'; exec bash -l"
}

phys_tmux() {
	$ssh_cmd " \
	export LC_ALL=zh_CN.UTF-8; \
	if tmux has-session -t $1 2>/dev/null; then \
		tmux att -t $1; \
	else \
		tmux new -t $1; \
	fi \
	"
}
