ssh_cmd="ssh -t chenxiaosong@172.21.20.210"

do_tmux() {
	if [ $# -eq 2 ]; then
		case "$2" in
		pm|phys|physical)
			phys_tmux $1
			;;
		docker)
			docker_tmux $1 true
			;;
		non_root_docker)
			docker_tmux $1 false
			;;
		vm)
			vm_tmux $1
			;;
		*)
			usage
			;;
		esac
	elif [ $# -eq 3 ]; then
		local ai_arg=$3
		case "$2" in
		vm)
			vm_tmux $1 $ai_arg
			;;
		*)
			usage
			;;
		esac
	elif [ $# -eq 1 ]; then
		docker_tmux $1 true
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
	if [ $# -eq 2 ]; then
		$ssh_cmd " \
		. vm-ssh.sh ' \
		. ssh-from-ai.sh $2 \
		'"
	else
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
	fi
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

case "$1" in
1)
	session="tianyi"
	if tmux has-session -t $session 2>/dev/null; then
		tmux att -t $session;
	else
		tmux new -t $session;
	fi
	;;
2)
	do_tmux ai vm $2
	;;
3)
	do_tmux code non_root_docker
	;;
4)
	do_tmux build non_root_docker
	;;
5)
	do_tmux qemu01
	;;
6)
	do_tmux qemu02
	;;
7)
	do_tmux qemu03
	;;
8)
	do_tmux qemu04
	;;
9)
	do_tmux qemu05
	;;
*)
	if [ $# -ge 1 ]; then
		do_tmux $@
	else
		$ssh_cmd
	fi
esac


